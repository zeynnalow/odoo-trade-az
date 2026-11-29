# -*- coding: utf-8 -*-
from odoo import _, api, fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    acceptance_act_ids = fields.One2many(
        comodel_name='trade.delivery.acceptance',
        inverse_name='sale_order_id',
        string='Acceptance Acts',
    )
    acceptance_act_count = fields.Integer(
        string='Acceptance Acts Count',
        compute='_compute_acceptance_act_count',
    )

    @api.depends('acceptance_act_ids')
    def _compute_acceptance_act_count(self):
        """Count linked delivery acceptance acts for the smart button."""
        for order in self:
            order.acceptance_act_count = len(order.acceptance_act_ids)

    def action_view_acceptance_acts(self):
        """Open linked delivery acceptance acts for this sale order."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'trade_system.action_delivery_acceptance'
        )
        acts = self.acceptance_act_ids
        if len(acts) == 1:
            action['views'] = [(False, 'form')]
            action['res_id'] = acts.id
        else:
            action['domain'] = [('id', 'in', acts.ids)]
        action['context'] = {
            'default_sale_order_id': self.id,
            'default_partner_id': self.partner_id.id,
        }
        return action

    def action_create_acceptance_act(self):
        """Create a delivery acceptance act pre-filled from this sale order."""
        self.ensure_one()
        lines_vals = [
            (0, 0, {
                'product_id': line.product_id.id,
                'description': line.name,
                'quantity': line.product_uom_qty,
                'uom_id': line.product_uom.id,
                'unit_price': line.price_unit,
            })
            for line in self.order_line.filtered(
                lambda l: not l.display_type and l.product_id
            )
        ]

        act_vals = {
            'sale_order_id': self.id,
            'partner_id': self.partner_id.id,
            'company_id': self.company_id.id,
            'line_ids': lines_vals,
        }

        picking = self.env['stock.picking']
        if 'picking_ids' in self._fields:
            picking = self.picking_ids.filtered(
                lambda p: p.state != 'cancel' and p.picking_type_code == 'outgoing'
            )[:1]
            if picking:
                act_vals['picking_id'] = picking.id
                if picking.driver_name:
                    act_vals['driver_name'] = picking.driver_name
                if picking.vehicle_plate:
                    act_vals['vehicle_plate'] = picking.vehicle_plate

        act = self.env['trade.delivery.acceptance'].create(act_vals)
        if picking and not picking.acceptance_act_id:
            picking.acceptance_act_id = act.id

        return {
            'type': 'ir.actions.act_window',
            'name': _('Delivery Acceptance Act'),
            'res_model': 'trade.delivery.acceptance',
            'view_mode': 'form',
            'res_id': act.id,
            'target': 'current',
        }
