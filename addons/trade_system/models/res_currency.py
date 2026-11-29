# -*- coding: utf-8 -*-
from datetime import timedelta
import logging
import xml.etree.ElementTree as ET

import requests

from odoo import _, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

CBAR_URL_TEMPLATE = 'https://cbar.az/currencies/{}.xml'
CBAR_REQUEST_TIMEOUT = 15


class ResCurrency(models.Model):
    _inherit = 'res.currency'

    def _fetch_cbar_xml(self, target_date):
        """Fetch raw CBAR daily exchange rate XML for the given date."""
        date_str = target_date.strftime('%d.%m.%Y')
        url = CBAR_URL_TEMPLATE.format(date_str)
        response = requests.get(url, timeout=CBAR_REQUEST_TIMEOUT)
        response.raise_for_status()
        return response.content

    def _parse_and_store_cbar_rates(self, xml_content, rate_date):
        """Parse CBAR XML payload and create or update res.currency.rate records."""
        if not xml_content:
            raise ValueError("Empty CBAR XML payload.")
        try:
            root = ET.fromstring(xml_content)
        except ET.ParseError as exc:
            raise ValueError(f"Malformed CBAR XML payload: {exc}") from exc

        foreign_val_types = [
            vt for vt in root.findall('ValType')
            if vt.get('Type') == 'Xarici valyutalar'
        ]
        if not foreign_val_types:
            raise ValueError("Invalid CBAR XML structure: missing 'Xarici valyutalar' ValType.")

        Currency = self.env['res.currency'].with_context(active_test=False)
        Rate = self.env['res.currency.rate']
        company = self.env.company.root_id or self.env.company
        updated_count = 0

        for val_type in foreign_val_types:
            for valute in val_type.findall('Valute'):
                code = (valute.get('Code') or '').strip()
                nominal_el = valute.find('Nominal')
                value_el = valute.find('Value')
                if not code or nominal_el is None or value_el is None:
                    continue
                if not nominal_el.text or not value_el.text:
                    continue

                try:
                    nominal_str = nominal_el.text.strip().replace(' ', '').replace('t.u.', '1')
                    value_str = value_el.text.strip().replace(' ', '')
                    nominal = float(nominal_str)
                    value = float(value_str)
                except ValueError:
                    _logger.warning("Skipping invalid numeric CBAR entry for %s", code)
                    continue

                if nominal <= 0 or value <= 0:
                    _logger.warning("Skipping non-positive CBAR rate for %s", code)
                    continue

                currency = Currency.search([('name', '=', code)], limit=1)
                if not currency:
                    continue

                # CBAR quotes: <nominal> foreign_currency = <value> AZN
                # Odoo stores: 1 company_currency = rate * foreign_currency
                rate_value = nominal / value

                existing = Rate.search([
                    ('currency_id', '=', currency.id),
                    ('company_id', '=', company.id),
                    ('name', '=', rate_date),
                ], limit=1)

                if existing:
                    existing.write({'rate': rate_value})
                else:
                    Rate.create({
                        'currency_id': currency.id,
                        'company_id': company.id,
                        'name': rate_date,
                        'rate': rate_value,
                    })
                updated_count += 1

        _logger.info("CBAR rates updated for %s (%d currencies)", rate_date, updated_count)
        return updated_count

    def _cron_update_cbar_rates(self, raise_on_error=False):
        """Scheduled action to fetch daily AZN rates from CBAR with yesterday fallback."""
        today = fields.Date.today()
        date_str = today.strftime('%d.%m.%Y')

        try:
            xml_content = self._fetch_cbar_xml(today)
            return self._parse_and_store_cbar_rates(xml_content, today)
        except (requests.exceptions.RequestException, ValueError) as exc:
            _logger.warning("CBAR rate fetch failed for %s: %s", date_str, exc)

        yesterday = today - timedelta(days=1)
        yesterday_str = yesterday.strftime('%d.%m.%Y')
        try:
            xml_content = self._fetch_cbar_xml(yesterday)
            return self._parse_and_store_cbar_rates(xml_content, today)
        except (requests.exceptions.RequestException, ValueError) as fallback_exc:
            _logger.error(
                "CBAR fallback rate fetch also failed for %s: %s",
                yesterday_str,
                fallback_exc,
            )
            if raise_on_error:
                raise UserError(_(
                    "Unable to fetch CBAR exchange rates for %(today)s or %(yesterday)s: %(error)s",
                    today=date_str,
                    yesterday=yesterday_str,
                    error=fallback_exc,
                ))
        return 0

    def action_sync_cbar_rates(self):
        """Manually trigger CBAR exchange rate synchronization from the UI."""
        updated = self.env['res.currency']._cron_update_cbar_rates(raise_on_error=True)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('CBAR Exchange Rates'),
                'message': _('Synchronized %d currency rates from CBAR.', updated),
                'type': 'success',
                'sticky': False,
            },
        }
