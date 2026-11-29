# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class TradeDeliveryAcceptance(models.Model):
    _name = 'trade.delivery.acceptance'
    _description = 'Delivery Acceptance Act (Qəbul-Təhvil Aktı)'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_act desc, id desc'

    name = fields.Char(
        string='Akt №',
        readonly=True,
        default='New',
        copy=False,
        tracking=True,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Qaralama'),
            ('confirmed', 'Təsdiqlənib'),
            ('in_transit', 'Yolda'),
            ('delivered', 'Çatdırılıb'),
            ('accepted', 'Qəbul edilib'),
            ('done', 'Tamamlandı'),
            ('cancelled', 'Ləğv edilib'),
        ],
        string='Vəziyyət',
        default='draft',
        required=True,
        copy=False,
        tracking=True,
    )
    date_act = fields.Date(
        string='Akt tarixi',
        default=fields.Date.today,
        required=True,
        tracking=True,
    )
    date_delivery = fields.Date(
        string='Təhvil tarixi',
        tracking=True,
    )
    sale_order_id = fields.Many2one(
        comodel_name='sale.order',
        string='Satış sifarişi',
        ondelete='restrict',
        tracking=True,
    )
    picking_id = fields.Many2one(
        comodel_name='stock.picking',
        string='Çatdırılma',
        ondelete='set null',
        tracking=True,
    )
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Müştəri',
        required=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Şirkət',
        default=lambda self: self.env.company,
        required=True,
    )
    currency_id = fields.Many2one(
        comodel_name='res.currency',
        string='Valyuta',
        related='company_id.currency_id',
        store=True,
        readonly=True,
    )
    driver_name = fields.Char(
        string='Sürücü',
        tracking=True,
    )
    vehicle_plate = fields.Char(
        string='Nömrə nişanı',
        tracking=True,
    )
    line_ids = fields.One2many(
        comodel_name='trade.delivery.acceptance.line',
        inverse_name='acceptance_id',
        string='Məhsul sətirləri',
        copy=True,
    )
    amount_total = fields.Float(
        string='Ümumi məbləğ',
        compute='_compute_amount_total',
        store=True,
    )
    notes = fields.Text(
        string='Qeydlər',
    )
    sender_signature = fields.Char(
        string='Təhvil verən',
    )
    receiver_signature = fields.Char(
        string='Qəbul edən',
    )

    @api.depends('line_ids.subtotal')
    def _compute_amount_total(self):
        """Compute total amount as the sum of all line subtotals."""
        for rec in self:
            rec.amount_total = sum(rec.line_ids.mapped('subtotal'))

    def action_confirm(self):
        """Confirm acceptance act and assign sequence number if still New."""
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_(
                    "Only draft acceptance acts can be confirmed."
                ))
            if not rec.name or rec.name == 'New':
                rec.name = (
                    self.env['ir.sequence'].next_by_code('trade.delivery.acceptance')
                    or 'New'
                )
            rec.state = 'confirmed'

    def action_send_transit(self):
        """Move confirmed acceptance act to in_transit after verifying driver details."""
        for rec in self:
            if rec.state != 'confirmed':
                raise UserError(_(
                    "Only confirmed acceptance acts can be sent to transit."
                ))
            if not rec.driver_name or not rec.vehicle_plate:
                raise UserError(_(
                    "Driver name and vehicle plate are required before sending to transit! "
                    "(Yola salmaq üçün sürücü adı və nömrə nişanı daxil edilməlidir!)"
                ))
            rec.state = 'in_transit'

    def action_deliver(self):
        """Mark in-transit acceptance act as delivered and record delivery date."""
        for rec in self:
            if rec.state != 'in_transit':
                raise UserError(_(
                    "Only in-transit acceptance acts can be marked as delivered."
                ))
            rec.write({
                'date_delivery': fields.Date.today(),
                'state': 'delivered',
            })

    def action_accept(self):
        """Accept delivered goods after verifying at least one product line exists."""
        for rec in self:
            if rec.state != 'delivered':
                raise UserError(_(
                    "Only delivered acceptance acts can be accepted."
                ))
            if not rec.line_ids:
                raise UserError(_(
                    "At least one product line is required to accept the delivery! "
                    "(Qəbul etmək üçün ən azı bir məhsul sətri olmalıdır!)"
                ))
            rec.state = 'accepted'

    def action_done(self):
        """Finalize accepted delivery acceptance act."""
        for rec in self:
            if rec.state != 'accepted':
                raise UserError(_(
                    "Only accepted acts can be marked as done."
                ))
            rec.state = 'done'

    def action_cancel(self):
        """Cancel a draft or confirmed acceptance act."""
        for rec in self:
            if rec.state not in ('draft', 'confirmed'):
                raise UserError(_(
                    "Only draft or confirmed acceptance acts can be cancelled."
                ))
            rec.state = 'cancelled'

    def action_reset_draft(self):
        """Reset a cancelled acceptance act back to draft."""
        for rec in self:
            if rec.state != 'cancelled':
                raise UserError(_(
                    "Only cancelled acceptance acts can be reset to draft."
                ))
            rec.state = 'draft'


class TradeDeliveryAcceptanceLine(models.Model):
    _name = 'trade.delivery.acceptance.line'
    _description = 'Delivery Acceptance Line'

    acceptance_id = fields.Many2one(
        comodel_name='trade.delivery.acceptance',
        string='Qəbul aktı',
        ondelete='cascade',
        required=True,
    )
    currency_id = fields.Many2one(
        related='acceptance_id.currency_id',
        readonly=True,
    )
    product_id = fields.Many2one(
        comodel_name='product.product',
        string='Məhsul',
        required=True,
    )
    description = fields.Char(
        string='Təsvir',
    )
    quantity = fields.Float(
        string='Miqdar',
        default=1.0,
    )
    uom_id = fields.Many2one(
        comodel_name='uom.uom',
        string='Ölçü vahidi',
    )
    unit_price = fields.Float(
        string='Qiymət',
    )
    subtotal = fields.Float(
        string='Cəmi',
        compute='_compute_subtotal',
        store=True,
    )

    @api.depends('quantity', 'unit_price')
    def _compute_subtotal(self):
        """Compute line subtotal as quantity multiplied by unit price."""
        for line in self:
            line.subtotal = line.quantity * line.unit_price

    @api.onchange('product_id')
    def _onchange_product_id(self):
        """Populate description, unit price, and UoM from selected product."""
        if self.product_id:
            self.description = self.product_id.name
            self.unit_price = self.product_id.list_price
            self.uom_id = self.product_id.uom_id
