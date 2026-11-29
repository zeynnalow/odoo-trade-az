# -*- coding: utf-8 -*-
from odoo import fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    driver_name = fields.Char(
        string='Sürücü',
        tracking=True,
    )
    vehicle_plate = fields.Char(
        string='Nömrə nişanı',
        tracking=True,
    )
    acceptance_act_id = fields.Many2one(
        comodel_name='trade.delivery.acceptance',
        string='Qəbul aktı',
        ondelete='set null',
        tracking=True,
    )
