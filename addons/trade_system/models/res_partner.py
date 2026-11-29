# -*- coding: utf-8 -*-
import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResPartner(models.Model):
    _inherit = 'res.partner'

    voen = fields.Char(
        string='VÖEN',
        index=True,
        copy=False,
        help='10-digit Azerbaijani tax identification number (VÖEN).',
    )

    _sql_constraints = [
        (
            'voen_unique',
            'unique(voen)',
            'This VÖEN is already registered to another partner!',
        ),
    ]

    @api.constrains('voen')
    def _check_voen(self):
        """Validate 10-digit Azerbaijani VÖEN format and entity type digit."""
        for partner in self:
            if not partner.voen:
                continue
            if not re.fullmatch(r'[0-9]{10}', partner.voen):
                raise ValidationError(_(
                    "VÖEN must be exactly 10 digits! "
                    "(VÖEN tam 10 rəqəmdən ibarət olmalıdır!)"
                ))
            if partner.voen[-1] not in ('1', '2'):
                raise ValidationError(_(
                    "The last digit of VÖEN must be '1' (legal entity) or '2' (individual)! "
                    "(VÖEN-in sonuncu rəqəmi '1' (hüquqi şəxs) və ya '2' (fiziki şəxs) olmalıdır!)"
                ))
