# -*- coding: utf-8 -*-
from datetime import date
import re
from unittest.mock import patch

from psycopg2 import IntegrityError
import requests

from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import HttpCase, TransactionCase, tagged
from odoo.tools import mute_logger


SAMPLE_CBAR_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<ValCurs Date="29.11.2026" Name="AZN Exchange Rates" Description="CBAR">
    <ValType Type="Bank metallari">
        <Valute Code="XAU">
            <Nominal>1 t.u.</Nominal>
            <Name>Gold</Name>
            <Value>4500.00</Value>
        </Valute>
    </ValType>
    <ValType Type="Xarici valyutalar">
        <Valute Code="USD">
            <Nominal>1</Nominal>
            <Name>US Dollar</Name>
            <Value>1.7000</Value>
        </Valute>
        <Valute Code="EUR">
            <Nominal>1</Nominal>
            <Name>Euro</Name>
            <Value>1.8500</Value>
        </Valute>
        <Valute Code="KRW">
            <Nominal>100</Nominal>
            <Name>South Korean Won</Name>
            <Value>0.1250</Value>
        </Valute>
    </ValType>
</ValCurs>
"""


class TestVoenValidation(TransactionCase):
    """Tests for 10-digit Azerbaijani VÖEN validation and uniqueness on res.partner."""

    def test_valid_voen_legal_entity(self):
        partner = self.env['res.partner'].create({
            'name': 'Legal Entity Partner',
            'voen': '7000000011',
        })
        self.assertEqual(partner.voen, '7000000011')

    def test_valid_voen_individual(self):
        partner = self.env['res.partner'].create({
            'name': 'Individual Partner',
            'voen': '7000000022',
        })
        self.assertEqual(partner.voen, '7000000022')

    def test_invalid_voen_too_short(self):
        with self.assertRaises(ValidationError):
            self.env['res.partner'].create({
                'name': 'Short VOEN',
                'voen': '123456789',
            })

    def test_invalid_voen_too_long(self):
        with self.assertRaises(ValidationError):
            self.env['res.partner'].create({
                'name': 'Long VOEN',
                'voen': '70000000111',
            })

    def test_invalid_voen_non_numeric(self):
        with self.assertRaises(ValidationError):
            self.env['res.partner'].create({
                'name': 'Alpha VOEN',
                'voen': '123456789A',
            })

    def test_invalid_voen_bad_last_digit(self):
        with self.assertRaises(ValidationError):
            self.env['res.partner'].create({
                'name': 'Bad Last Digit VOEN',
                'voen': '7000000015',
            })

    def test_voen_uniqueness(self):
        self.env['res.partner'].create({
            'name': 'First Partner',
            'voen': '7000000031',
        })
        with self.cr.savepoint(), mute_logger('odoo.sql_db'):
            with self.assertRaises(IntegrityError):
                self.env['res.partner'].create({
                    'name': 'Duplicate Partner',
                    'voen': '7000000031',
                })

    def test_empty_voen_allowed(self):
        p1 = self.env['res.partner'].create({'name': 'No VOEN 1'})
        p2 = self.env['res.partner'].create({'name': 'No VOEN 2'})
        self.assertFalse(p1.voen)
        self.assertFalse(p2.voen)


class TestDeliveryAcceptance(TransactionCase):
    """Tests for trade.delivery.acceptance workflow, sequence, and totals."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({
            'name': 'Test Trade Customer',
            'voen': '7000000041',
        })
        cls.product_a = cls.env['product.product'].create({
            'name': 'Test Product A',
            'type': 'consu',
            'list_price': 25.0,
        })
        cls.product_b = cls.env['product.product'].create({
            'name': 'Test Product B',
            'type': 'consu',
            'list_price': 10.0,
        })

    def test_create_acceptance_act(self):
        act = self.env['trade.delivery.acceptance'].create({
            'partner_id': self.partner.id,
        })
        self.assertEqual(act.state, 'draft')
        self.assertEqual(act.name, 'New')
        self.assertEqual(act.partner_voen, '7000000041')

    def test_confirm_assigns_sequence(self):
        act = self.env['trade.delivery.acceptance'].create({
            'partner_id': self.partner.id,
        })
        act.action_confirm()
        self.assertEqual(act.state, 'confirmed')
        self.assertTrue(act.name.startswith('ACT/'))

    def test_full_state_flow(self):
        act = self.env['trade.delivery.acceptance'].create({
            'partner_id': self.partner.id,
            'driver_name': 'Kamran Aliyev',
            'vehicle_plate': '10-AA-100',
            'line_ids': [
                (0, 0, {
                    'product_id': self.product_a.id,
                    'quantity': 2.0,
                    'unit_price': 25.0,
                }),
            ],
        })
        act.action_confirm()
        self.assertEqual(act.state, 'confirmed')
        act.action_send_transit()
        self.assertEqual(act.state, 'in_transit')
        act.action_deliver()
        self.assertEqual(act.state, 'delivered')
        self.assertTrue(act.date_delivery)
        act.action_accept()
        self.assertEqual(act.state, 'accepted')
        act.action_done()
        self.assertEqual(act.state, 'done')

    def test_transit_requires_driver(self):
        act = self.env['trade.delivery.acceptance'].create({
            'partner_id': self.partner.id,
        })
        act.action_confirm()
        with self.assertRaises(UserError):
            act.action_send_transit()

    def test_accept_requires_lines(self):
        act = self.env['trade.delivery.acceptance'].create({
            'partner_id': self.partner.id,
            'driver_name': 'Kamran Aliyev',
            'vehicle_plate': '10-AA-100',
        })
        act.action_confirm()
        act.action_send_transit()
        act.action_deliver()
        with self.assertRaises(UserError):
            act.action_accept()

    def test_amount_total_computation(self):
        act = self.env['trade.delivery.acceptance'].create({
            'partner_id': self.partner.id,
            'line_ids': [
                (0, 0, {
                    'product_id': self.product_a.id,
                    'quantity': 3.0,
                    'unit_price': 20.0,
                }),
                (0, 0, {
                    'product_id': self.product_b.id,
                    'quantity': 4.0,
                    'unit_price': 15.0,
                }),
            ],
        })
        self.assertAlmostEqual(act.amount_total, 120.0)

    def test_cancel_and_reset(self):
        act = self.env['trade.delivery.acceptance'].create({
            'partner_id': self.partner.id,
        })
        act.action_cancel()
        self.assertEqual(act.state, 'cancelled')
        act.action_reset_draft()
        self.assertEqual(act.state, 'draft')


class TestSaleOrderIntegration(TransactionCase):
    """Tests for Sale Order and Stock Picking integration with acceptance acts."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({
            'name': 'SO Integration Customer',
            'voen': '7000000051',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'SO Integration Product',
            'type': 'consu',
            'list_price': 50.0,
        })

    def test_create_act_from_sale_order(self):
        so = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [
                (0, 0, {
                    'product_id': self.product.id,
                    'product_uom_qty': 3.0,
                    'price_unit': 50.0,
                }),
            ],
        })
        so.action_confirm()
        action = so.action_create_acceptance_act()
        act = self.env['trade.delivery.acceptance'].browse(action['res_id'])
        self.assertTrue(act.exists())
        self.assertEqual(act.sale_order_id, so)
        self.assertEqual(act.partner_id, self.partner)
        self.assertEqual(len(act.line_ids), 1)
        self.assertAlmostEqual(act.amount_total, 150.0)
        if so.picking_ids:
            picking = so.picking_ids[0]
            self.assertEqual(picking.acceptance_act_id, act)
            picking.write({
                'driver_name': 'Rauf Mammadov',
                'vehicle_plate': '90-XY-999',
            })
            self.assertEqual(picking.driver_name, 'Rauf Mammadov')
            self.assertEqual(picking.vehicle_plate, '90-XY-999')

    def test_smart_button_count(self):
        so = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [
                (0, 0, {
                    'product_id': self.product.id,
                    'product_uom_qty': 1.0,
                    'price_unit': 50.0,
                }),
            ],
        })
        so.action_create_acceptance_act()
        so.action_create_acceptance_act()
        self.assertEqual(so.acceptance_act_count, 2)
        view_action = so.action_view_acceptance_acts()
        self.assertIn('domain', view_action)


class TestCbarRateParsing(TransactionCase):
    """Tests for CBAR XML exchange rate parsing and error handling."""

    def test_parse_valid_xml(self):
        Currency = self.env['res.currency'].with_context(active_test=False)
        Rate = self.env['res.currency.rate']
        company = self.env.company.root_id or self.env.company
        rate_date = date(2026, 11, 29)

        updated = self.env['res.currency']._parse_and_store_cbar_rates(SAMPLE_CBAR_XML, rate_date)
        self.assertGreaterEqual(updated, 2)

        usd = Currency.search([('name', '=', 'USD')], limit=1)
        eur = Currency.search([('name', '=', 'EUR')], limit=1)
        usd_rate = Rate.search([
            ('currency_id', '=', usd.id),
            ('company_id', '=', company.id),
            ('name', '=', rate_date),
        ], limit=1)
        eur_rate = Rate.search([
            ('currency_id', '=', eur.id),
            ('company_id', '=', company.id),
            ('name', '=', rate_date),
        ], limit=1)
        self.assertTrue(usd_rate)
        self.assertTrue(eur_rate)
        self.assertAlmostEqual(usd_rate.rate, 1.0 / 1.7, places=6)
        self.assertAlmostEqual(eur_rate.rate, 1.0 / 1.85, places=6)

    def test_parse_handles_nominal_100(self):
        Currency = self.env['res.currency'].with_context(active_test=False)
        Rate = self.env['res.currency.rate']
        company = self.env.company.root_id or self.env.company
        rate_date = date(2026, 11, 29)

        self.env['res.currency']._parse_and_store_cbar_rates(SAMPLE_CBAR_XML, rate_date)
        krw = Currency.search([('name', '=', 'KRW')], limit=1)
        krw_rate = Rate.search([
            ('currency_id', '=', krw.id),
            ('company_id', '=', company.id),
            ('name', '=', rate_date),
        ], limit=1)
        self.assertTrue(krw_rate)
        self.assertAlmostEqual(krw_rate.rate, 100.0 / 0.125, places=6)

    def test_cron_and_manual_error_handling(self):
        with patch(
            'odoo.addons.trade_system.models.res_currency.requests.get',
            side_effect=requests.exceptions.Timeout('timed out'),
        ), mute_logger('odoo.addons.trade_system.models.res_currency'):
            self.assertEqual(self.env['res.currency']._cron_update_cbar_rates(), 0)
            with self.assertRaises(UserError):
                self.env['res.currency'].action_sync_cbar_rates()


@tagged('post_install', '-at_install')
class TestAcceptancePdfAndPortal(HttpCase):
    """Tests for QWeb PDF report generation and the public /track portal."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({
            'name': 'Portal Test Customer',
            'voen': '7000000061',
            'street': '42 Nizami St',
            'city': 'Baku',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Portal Tracked Widget',
            'type': 'consu',
            'list_price': 88.50,
        })
        cls.act = cls.env['trade.delivery.acceptance'].create({
            'partner_id': cls.partner.id,
            'driver_name': 'Elchin Hasanov',
            'vehicle_plate': '10-TS-555',
            'sender_signature': 'Sender Name',
            'receiver_signature': 'Receiver Name',
            'line_ids': [
                (0, 0, {
                    'product_id': cls.product.id,
                    'description': 'Tracked Widget Line',
                    'quantity': 4.0,
                    'unit_price': 88.50,
                }),
            ],
        })
        cls.act.action_confirm()

    def test_qweb_pdf_rendering(self):
        report = self.env.ref('trade_system.action_report_acceptance_act')
        pdf_bytes, fmt = self.env['ir.actions.report'].with_context(
            force_report_rendering=True,
        )._render_qweb_pdf(
            report.report_name, [self.act.id],
        )
        self.assertEqual(fmt, 'pdf')
        self.assertTrue(pdf_bytes.startswith(b'%PDF-'))

    def test_portal_tracking_route(self):
        res_get = self.url_open('/track')
        self.assertEqual(res_get.status_code, 200)
        self.assertIn('Delivery Acceptance Tracking', res_get.text)

        match = re.search(r'name="csrf_token" value="([^"]+)"', res_get.text)
        self.assertIsNotNone(match)
        csrf_token = match.group(1)

        # Unmatched VÖEN must fail cleanly
        res_bad = self.url_open('/track', data={
            'csrf_token': csrf_token,
            'act_number': self.act.name,
            'voen': '7000000091',
        })
        self.assertEqual(res_bad.status_code, 200)
        self.assertIn('No delivery acceptance act was found', res_bad.text)

        # Matched Act Number + Partner VÖEN shows act info without exposing price/cost
        res_ok = self.url_open('/track', data={
            'csrf_token': csrf_token,
            'act_number': self.act.name,
            'voen': '7000000061',
        })
        self.assertEqual(res_ok.status_code, 200)
        self.assertIn(self.act.name, res_ok.text)
        self.assertIn('Portal Test Customer', res_ok.text)
        self.assertIn('Elchin Hasanov', res_ok.text)
        self.assertIn('Tracked Widget Line', res_ok.text)
        self.assertNotIn('88.5', res_ok.text)
