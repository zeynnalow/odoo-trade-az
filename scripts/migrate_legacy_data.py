#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Legacy Data Migration Script for TradeSystem
Imports products and customers from CSV into Odoo 18 via XML-RPC.

Usage:
    python migrate_legacy_data.py --url http://localhost:8069 \
        --db trade_db --user admin --password admin
"""

import argparse
import csv
import logging
import os
import sys
import xmlrpc.client

logging.basicConfig(
    level=logging.INFO,
    format='%(message)s',
)
logger = logging.getLogger('trade_migration')


def parse_args():
    """Parse command-line arguments for Odoo connection and sample data directory."""
    parser = argparse.ArgumentParser(
        description='Import legacy customers and products into Odoo 18 via XML-RPC.',
    )
    parser.add_argument('--url', default='http://localhost:8069', help='Odoo base URL')
    parser.add_argument('--db', default='trade_db', help='Target Odoo database name')
    parser.add_argument('--user', default='admin', help='Odoo login username')
    parser.add_argument('--password', default='admin', help='Odoo user password')
    parser.add_argument(
        '--data-dir',
        default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sample_data'),
        help='Directory containing customers.csv and products.csv',
    )
    return parser.parse_args()


def authenticate(url, db, user, password):
    """Authenticate against Odoo XML-RPC common endpoint and return (uid, object_proxy)."""
    base_url = url.rstrip('/')
    common = xmlrpc.client.ServerProxy(f'{base_url}/xmlrpc/2/common', allow_none=True)
    uid = common.authenticate(db, user, password, {})
    if not uid:
        raise RuntimeError(f'Authentication failed for user "{user}" on database "{db}".')
    models = xmlrpc.client.ServerProxy(f'{base_url}/xmlrpc/2/object', allow_none=True)
    logger.info('Authenticated as %s (uid=%s)', user, uid)
    return uid, models


def import_customers(models, db, uid, password, csv_path):
    """Idempotently import customers from CSV keyed by unique VÖEN."""
    logger.info('--- Importing Customers ---')
    created = skipped = errors = 0

    with open(csv_path, mode='r', encoding='utf-8', newline='') as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            name = (row.get('name') or '').strip()
            voen = (row.get('voen') or '').strip()
            try:
                if voen:
                    existing_ids = models.execute_kw(
                        db, uid, password,
                        'res.partner', 'search',
                        [[['voen', '=', voen]]],
                        {'limit': 1},
                    )
                    if existing_ids:
                        logger.info('[SKIP] %s (VÖEN: %s)', name, voen)
                        skipped += 1
                        continue

                vals = {
                    'name': name,
                    'voen': voen or False,
                    'phone': (row.get('phone') or '').strip() or False,
                    'email': (row.get('email') or '').strip() or False,
                    'street': (row.get('street') or '').strip() or False,
                    'city': (row.get('city') or '').strip() or False,
                    'is_company': (row.get('is_company') or '').strip().lower() == 'true',
                }
                models.execute_kw(db, uid, password, 'res.partner', 'create', [vals])
                logger.info('[CREATE] %s (VÖEN: %s)', name, voen or 'N/A')
                created += 1
            except Exception as exc:
                logger.error('[ERROR] Customer %s (%s): %s', name, voen, exc)
                errors += 1

    return created, skipped, errors


def import_products(models, db, uid, password, csv_path):
    """Idempotently import products from CSV keyed by default_code."""
    logger.info('--- Importing Products ---')
    created = skipped = errors = 0

    with open(csv_path, mode='r', encoding='utf-8', newline='') as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            name = (row.get('name') or '').strip()
            default_code = (row.get('default_code') or '').strip()
            try:
                if default_code:
                    existing_ids = models.execute_kw(
                        db, uid, password,
                        'product.template', 'search',
                        [[['default_code', '=', default_code]]],
                        {'limit': 1},
                    )
                    if existing_ids:
                        logger.info('[SKIP] %s (%s)', name, default_code)
                        skipped += 1
                        continue

                vals = {
                    'name': name,
                    'default_code': default_code or False,
                    'list_price': float(row.get('list_price') or 0.0),
                    'type': (row.get('type') or 'consu').strip(),
                    'barcode': (row.get('barcode') or '').strip() or False,
                }

                categ_name = (row.get('categ_name') or '').strip()
                if categ_name:
                    categ_ids = models.execute_kw(
                        db, uid, password,
                        'product.category', 'search',
                        [[['name', '=', categ_name]]],
                        {'limit': 1},
                    )
                    if categ_ids:
                        vals['categ_id'] = categ_ids[0]

                models.execute_kw(db, uid, password, 'product.template', 'create', [vals])
                logger.info('[CREATE] %s (%s)', name, default_code or 'N/A')
                created += 1
            except Exception as exc:
                logger.error('[ERROR] Product %s (%s): %s', name, default_code, exc)
                errors += 1

    return created, skipped, errors


def main():
    """Run legacy CSV migration into Odoo."""
    args = parse_args()
    customers_csv = os.path.join(args.data_dir, 'customers.csv')
    products_csv = os.path.join(args.data_dir, 'products.csv')

    try:
        uid, models = authenticate(args.url, args.db, args.user, args.password)
    except Exception as exc:
        logger.error('Connection/authentication error: %s', exc)
        sys.exit(1)

    c_created, c_skipped, c_errors = import_customers(
        models, args.db, uid, args.password, customers_csv,
    )
    p_created, p_skipped, p_errors = import_products(
        models, args.db, uid, args.password, products_csv,
    )

    logger.info('=== Summary ===')
    logger.info('Customers: %d created, %d skipped, %d errors', c_created, c_skipped, c_errors)
    logger.info('Products:  %d created, %d skipped, %d errors', p_created, p_skipped, p_errors)

    if c_errors or p_errors:
        sys.exit(1)


if __name__ == '__main__':
    main()
