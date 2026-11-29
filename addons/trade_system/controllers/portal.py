# -*- coding: utf-8 -*-
import re

from odoo import _, http
from odoo.http import request

STATE_BADGE_CLASSES = {
    'draft': 'text-bg-info',
    'confirmed': 'text-bg-primary',
    'in_transit': 'text-bg-primary',
    'delivered': 'text-bg-warning',
    'accepted': 'text-bg-success',
    'done': 'text-bg-success',
    'cancelled': 'text-bg-danger',
}


class TradeTrackingPortal(http.Controller):

    @http.route(
        '/track',
        type='http',
        auth='public',
        website=True,
        methods=['GET', 'POST'],
        sitemap=True,
    )
    def track_delivery_acceptance(self, **post):
        """Public tracking portal to look up a Delivery Acceptance Act by reference and partner VÖEN."""
        act_number = (post.get('act_number') or '').strip()
        voen = (post.get('voen') or '').strip()

        values = {
            'act_number': act_number,
            'voen': voen,
            'act_data': None,
            'error_message': None,
            'searched': False,
        }

        if request.httprequest.method == 'POST':
            values['searched'] = True
            if not act_number or not voen:
                values['error_message'] = _(
                    "Please enter both the Acceptance Act Number and Partner VÖEN."
                )
            elif act_number.lower() == 'new' or not re.fullmatch(r'[0-9]{10}', voen):
                values['error_message'] = _(
                    "Please provide a valid Acceptance Act Number and a 10-digit Partner VÖEN."
                )
            else:
                # Scoped read-only sudo() lookup verified by exact act number + partner VÖEN
                act = request.env['trade.delivery.acceptance'].sudo().search([
                    ('name', '=', act_number),
                    ('partner_id.voen', '=', voen),
                ], limit=1)

                if not act:
                    values['error_message'] = _(
                        "No delivery acceptance act was found matching that Act Number and Partner VÖEN."
                    )
                else:
                    state_selection = dict(
                        act._fields['state']._description_selection(request.env)
                    )
                    values['act_data'] = {
                        'name': act.name,
                        'state': act.state,
                        'state_label': state_selection.get(act.state, act.state),
                        'badge_class': STATE_BADGE_CLASSES.get(act.state, 'text-bg-secondary'),
                        'date_act': act.date_act,
                        'date_delivery': act.date_delivery,
                        'partner_name': act.partner_id.name,
                        'partner_voen': act.partner_id.voen,
                        'driver_name': act.driver_name,
                        'vehicle_plate': act.vehicle_plate,
                        'lines': [
                            {
                                'index': idx,
                                'product_name': line.product_id.display_name,
                                'description': line.description or '',
                                'quantity': line.quantity,
                                'uom_name': line.uom_id.name or '',
                            }
                            for idx, line in enumerate(act.line_ids, start=1)
                        ],
                    }

        return request.render('trade_system.portal_delivery_tracking', values)
