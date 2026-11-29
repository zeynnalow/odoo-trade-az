# -*- coding: utf-8 -*-
{
    'name': 'TradeSystem',
    'version': '18.0.1.0.0',
    'category': 'Sales',
    'summary': 'Trade management with delivery acceptance for Azerbaijan',
    'description': """
TradeSystem — Odoo 18 Custom Module for Azerbaijani Trade Operations
=====================================================================
* Delivery Acceptance Act with full workflow state machine
* VÖEN (Tax ID) validation on partners
* QWeb PDF report for formal acceptance documents
* AZN exchange rate sync from Central Bank of Azerbaijan (cbar.az)
* Public customer delivery tracking portal
* Legacy data migration from CSV via XML-RPC
    """,
    'author': 'zeynnalow',
    'website': 'https://github.com/zeynnalow/odoo-trade-az',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'sale_management',
        'stock',
        'contacts',
        'website',
    ],
    'data': [
        'security/trade_system_groups.xml',
        'security/ir.model.access.csv',
        'data/sequence_data.xml',
        'data/cron_data.xml',
        'views/res_partner_views.xml',
        'views/delivery_acceptance_views.xml',
        'views/sale_order_views.xml',
        'views/stock_picking_views.xml',
        'views/menu_views.xml',
        'views/portal_templates.xml',
        'reports/acceptance_act_report.xml',
        'reports/acceptance_act_template.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
