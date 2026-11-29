# -*- coding: utf-8 -*-
from odoo import fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    driver_name = fields.Char(
        string='Driver',
        tracking=True,
    )
    vehicle_plate = fields.Char(
        string='Vehicle Plate',
        tracking=True,
    )
    acceptance_act_id = fields.Many2one(
        comodel_name='trade.delivery.acceptance',
        string='Acceptance Act',
        ondelete='set null',
        tracking=True,
    )
