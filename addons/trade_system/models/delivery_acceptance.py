# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class TradeDeliveryAcceptance(models.Model):
    _name = 'trade.delivery.acceptance'
    _description = 'Delivery Acceptance Act'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_act desc, id desc'

    name = fields.Char(
        string='Act Number',
        readonly=True,
        default='New',
        copy=False,
        tracking=True,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('in_transit', 'In Transit'),
            ('delivered', 'Delivered'),
            ('accepted', 'Accepted'),
            ('done', 'Done'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        copy=False,
        tracking=True,
    )
    date_act = fields.Date(
        string='Act Date',
        default=fields.Date.today,
        required=True,
        tracking=True,
    )
    date_delivery = fields.Date(
        string='Delivery Date',
        tracking=True,
    )
    sale_order_id = fields.Many2one(
        comodel_name='sale.order',
        string='Sale Order',
        ondelete='restrict',
        tracking=True,
    )
    picking_id = fields.Many2one(
        comodel_name='stock.picking',
        string='Delivery Order',
        ondelete='set null',
        tracking=True,
    )
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Customer',
        required=True,
        tracking=True,
    )
    partner_voen = fields.Char(
        related='partner_id.voen',
        string='Customer VÖEN',
        readonly=True,
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
    )
    currency_id = fields.Many2one(
        comodel_name='res.currency',
        string='Currency',
        related='company_id.currency_id',
        store=True,
        readonly=True,
    )
    driver_name = fields.Char(
        string='Driver',
        tracking=True,
    )
    vehicle_plate = fields.Char(
        string='Vehicle Plate',
        tracking=True,
    )
    line_ids = fields.One2many(
        comodel_name='trade.delivery.acceptance.line',
        inverse_name='acceptance_id',
        string='Product Lines',
        copy=True,
    )
    amount_total = fields.Float(
        string='Total Amount',
        compute='_compute_amount_total',
        store=True,
    )
    notes = fields.Text(
        string='Notes',
    )
    sender_signature = fields.Char(
        string='Delivered By',
    )
    receiver_signature = fields.Char(
        string='Received By',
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
        return True

    def action_send_transit(self):
        """Move confirmed acceptance act to in_transit after verifying driver details."""
        for rec in self:
            if rec.state != 'confirmed':
                raise UserError(_(
                    "Only confirmed acceptance acts can be sent to transit."
                ))
            if not rec.driver_name or not rec.vehicle_plate:
                raise UserError(_(
                    "Driver name and vehicle plate are required before sending to transit."
                ))
            rec.state = 'in_transit'
        return True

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
        return True

    def action_accept(self):
        """Accept delivered goods after verifying at least one product line exists."""
        for rec in self:
            if rec.state != 'delivered':
                raise UserError(_(
                    "Only delivered acceptance acts can be accepted."
                ))
            if not rec.line_ids:
                raise UserError(_(
                    "At least one product line is required to accept the delivery."
                ))
            rec.state = 'accepted'
        return True

    def action_done(self):
        """Finalize accepted delivery acceptance act."""
        for rec in self:
            if rec.state != 'accepted':
                raise UserError(_(
                    "Only accepted acts can be marked as done."
                ))
            rec.state = 'done'
        return True

    def action_cancel(self):
        """Cancel a draft or confirmed acceptance act."""
        for rec in self:
            if rec.state not in ('draft', 'confirmed'):
                raise UserError(_(
                    "Only draft or confirmed acceptance acts can be cancelled."
                ))
            rec.state = 'cancelled'
        return True

    def action_reset_draft(self):
        """Reset a cancelled acceptance act back to draft."""
        for rec in self:
            if rec.state != 'cancelled':
                raise UserError(_(
                    "Only cancelled acceptance acts can be reset to draft."
                ))
            rec.state = 'draft'
        return True


class TradeDeliveryAcceptanceLine(models.Model):
    _name = 'trade.delivery.acceptance.line'
    _description = 'Delivery Acceptance Line'

    acceptance_id = fields.Many2one(
        comodel_name='trade.delivery.acceptance',
        string='Acceptance Act',
        ondelete='cascade',
        required=True,
    )
    currency_id = fields.Many2one(
        related='acceptance_id.currency_id',
        readonly=True,
    )
    product_id = fields.Many2one(
        comodel_name='product.product',
        string='Product',
        required=True,
    )
    description = fields.Char(
        string='Description',
    )
    quantity = fields.Float(
        string='Quantity',
        default=1.0,
    )
    uom_id = fields.Many2one(
        comodel_name='uom.uom',
        string='Unit of Measure',
    )
    unit_price = fields.Float(
        string='Unit Price',
    )
    subtotal = fields.Float(
        string='Subtotal',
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
