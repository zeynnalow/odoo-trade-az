# TradeSystem (`odoo-trade-az`)

Odoo 18.0 Community module and migration toolkit tailored for Azerbaijani wholesale, retail, and distribution operations.

---

## Business Problem & Solution Overview

Companies operating in wholesale and physical goods distribution across Azerbaijan rely on legal handover documentation, partner tax verification, and daily Central Bank exchange rates that standard Odoo does not provide out of the box:

- **Delivery Acceptance Lifecycle:** Legally binding handover of goods requires a signed Delivery Acceptance Act (*Qəbul-Təhvil Aktı*) linking the commercial order, carrier details, delivered items, and dual party signatures. `trade_system` implements `trade.delivery.acceptance` as a first-class document model with a guarded workflow (`draft` → `confirmed` → `in_transit` → `delivered` → `accepted` → `done`, plus `cancelled` / reset-to-draft).
- **Partner Tax ID (VÖEN) Enforcement:** Azerbaijani tax identifiers consist of exactly 10 digits ending in `1` (legal entities) or `2` (individuals). The module extends `res.partner` with a unique, constraint-validated `voen` field so invalid or duplicate tax IDs are rejected at save time.
- **Daily CBAR Exchange Rates:** Multi-currency invoicing and reporting depend on official rates published by the Central Bank of Azerbaijan (`cbar.az`). An `ir.cron` job synchronizes daily AZN rates automatically, handles nominal scaling (e.g., `100` units), and falls back to the previous day's feed on weekends and holidays.
- **Customer Verification & Legacy Onboarding:** Customers can verify shipment status and dispatched quantities on the public `/track` portal using their Act Number and Partner VÖEN, while teams migrating from spreadsheets or 1C can import customers and products idempotently over XML-RPC.

---

## Architecture & Odoo 18 Technical Highlights

- **Core Model & State Machine (`trade.delivery.acceptance` / `trade.delivery.acceptance.line`):**
  - Inherits `mail.thread` and `mail.activity.mixin` for native `<chatter/>` audit tracking.
  - Assigns sequential references (`ACT/%(year)s/NNNN`) via `ir.sequence` upon confirmation (`action_confirm`).
  - Enforces transition guards in Python: `action_send_transit` requires `driver_name` and `vehicle_plate`; `action_accept` requires at least one product line; `action_deliver` records `date_delivery`.
  - Computes line subtotals (`quantity * unit_price`) and stored `amount_total` with `currency_id` support for native monetary widgets.
  - Displays a read-only related `partner_voen` field directly beneath `partner_id` on the form view.
  - Uses Odoo 18 `<list>` views, `<statusbar>`, `oe_subtotal_footer`, `badge` decorations, and role-based ACLs (`group_trade_user` without delete; `group_trade_manager` with full CRUD).
- **VÖEN Validation (`res.partner`):**
  - Adds indexed `voen` (`fields.Char`, `copy=False`) with PostgreSQL unique constraint `voen_unique` and `@api.constrains('voen')` validating `^[0-9]{10}$` and final digit `1` or `2`.
  - Intentionally omits `size=10` on the ORM field so oversized inputs are not silently truncated by `convert_to_cache` before constraint validation fires.
- **Sales & Warehouse Integration (`sale.order`, `stock.picking`):**
  - Adds `acceptance_act_ids`, reactive `@api.depends('acceptance_act_ids')` counter `acceptance_act_count`, an `oe_stat_button` smart button (`action_view_acceptance_acts`), and a `Create Acceptance Act` header action (`action_create_acceptance_act`) that pre-fills lines and links the active outgoing transfer.
  - Extends `stock.picking` with `driver_name`, `vehicle_plate`, and `acceptance_act_id`.
- **QWeb PDF Report (`trade_system.action_report_acceptance_act`):**
  - Built on `web.external_layout` with crisp `1px` bordered tables: document metadata, Supplier/Customer VÖEN requisition blocks, transport strip, itemized lines with monetary totals, notes, and dual signature/stamp boxes.
- **CBAR XML Rate Sync (`res.currency`):**
  - Parses `https://cbar.az/currencies/DD.MM.YYYY.xml` (`ValType[@Type="Xarici valyutalar"]`) with a 15-second HTTP timeout and converts quotes to Odoo's inverse rate (`nominal / value`).
  - Searches currencies with `active_test=False` so inactive currencies (e.g., `EUR`, `KRW`) also stay updated.
  - Configured via `data/cron_data.xml` (Odoo 18 compliant `ir.cron` without deprecated `numbercall` or `doall` fields), logging warnings/errors safely in cron mode and raising `UserError` on failure when triggered manually from **Configuration -> Sync CBAR Exchange Rates**.
- **Public Tracking Portal (`/track`):**
  - Implemented in `controllers/portal.py` using `website.layout` and Bootstrap 5 components with CSRF-protected `POST` lookup.
  - Strictly scopes `sudo()` to a read-only search matching both exact Act Number (`!= 'New'`) and 10-digit `partner_id.voen`, mapping only safe delivery tracking fields into a plain dictionary so internal users, costs, and unit prices are never exposed.
- **Legacy XML-RPC Migration CLI (`scripts/migrate_legacy_data.py`):**
  - Connects to `/xmlrpc/2/common` and `/xmlrpc/2/object` to import `customers.csv` (deduplicated by `voen`) and `products.csv` (deduplicated by `default_code`).
- **Azerbaijani Localization (`i18n/az.po`):**
  - Full GNU gettext translation catalog (`204` entries) covering model fields, states, buttons, menus, QWeb PDF headers, `/track` portal text, and Python validation messages.

---

## Project Directory Structure

```text
odoo-trade-az/
├── docker-compose.yml                  # Odoo 18.0 + PostgreSQL 16 services
├── odoo.conf                           # Server configuration (db_name=trade_db)
├── PLAN.md                             # Full technical specification
├── LICENSE                             # GNU LGPL-3.0
├── README.md
├── addons/
│   └── trade_system/
│       ├── __init__.py
│       ├── __manifest__.py
│       ├── controllers/
│       │   ├── __init__.py
│       │   └── portal.py               # Public /track delivery lookup controller
│       ├── data/
│       │   ├── cron_data.xml           # Daily CBAR rate sync ir.cron
│       │   └── sequence_data.xml       # ACT/YYYY/NNNN sequence
│       ├── i18n/
│       │   ├── az.po                   # Azerbaijani (az_AZ) translations
│       │   └── trade_system.pot        # Extracted translation template
│       ├── models/
│       │   ├── __init__.py
│       │   ├── delivery_acceptance.py  # Acceptance act + lines + state machine
│       │   ├── res_currency.py         # CBAR XML fetcher & rate parser
│       │   ├── res_partner.py          # VÖEN field + constraints
│       │   ├── sale_order.py           # Smart button & act creation from SO
│       │   └── stock_picking.py        # Driver, vehicle plate, linked act
│       ├── reports/
│       │   ├── acceptance_act_report.xml
│       │   └── acceptance_act_template.xml
│       ├── security/
│       │   ├── ir.model.access.csv
│       │   └── trade_system_groups.xml
│       ├── static/description/
│       │   └── icon.png
│       ├── tests/
│       │   ├── __init__.py
│       │   └── test_trade_system.py    # 22 unit + HttpCase tests
│       └── views/
│           ├── delivery_acceptance_views.xml
│           ├── menu_views.xml
│           ├── portal_templates.xml
│           ├── res_partner_views.xml
│           ├── sale_order_views.xml
│           └── stock_picking_views.xml
└── scripts/
    ├── migrate_legacy_data.py          # Idempotent XML-RPC CSV importer
    ├── requirements.txt
    └── sample_data/
        ├── customers.csv
        └── products.csv
```

---

## Quickstart Guide

### 1. Start Odoo 18 & Install `trade_system`

```bash
git clone https://github.com/zeynnalow/odoo-trade-az.git
cd odoo-trade-az
docker compose up -d
docker compose exec odoo odoo -d trade_db -i trade_system --stop-after-init
docker compose restart odoo
```

- **Backend:** http://localhost:8069/web/login (database: `trade_db`, default admin credentials in `odoo.conf` / Odoo init: `admin` / `admin`)
- **Public Tracking Portal:** http://localhost:8069/track

To stop the stack cleanly:

```bash
docker compose down
```

### 2. Run Automated Tests

Run the full `trade_system` suite (`TransactionCase` + `HttpCase`, 22 test methods):

```bash
docker compose up -d
docker compose exec odoo odoo -d trade_db -u trade_system --test-tags /trade_system --http-port=8070 --stop-after-init --log-level=test
```

*(Pass `--http-port=8070` when the main Odoo service is already bound to `8069`.)*

### 3. Import Legacy Sample Data via XML-RPC

```bash
pip install -r scripts/requirements.txt
python scripts/migrate_legacy_data.py \
    --url http://localhost:8069 \
    --db trade_db \
    --user admin \
    --password admin \
    --data-dir scripts/sample_data
```

Re-running the script skips existing records matched by `voen` (customers) or `default_code` (products).

### 4. Enable Azerbaijani Language (`az_AZ`)

1. Log in as an administrator and activate **Settings → Translations → Languages → Azerbaijani / Azərbaycanca (`az_AZ`)**.
2. Alternatively, load translations via CLI during module upgrade:

```bash
docker compose exec odoo odoo -d trade_db -u trade_system --load-language=az_AZ --stop-after-init
```

3. Switch the user profile language to **Azerbaijani / Azərbaycanca** in **Preferences**.

---

## License

Licensed under **LGPL-3.0**. See [LICENSE](LICENSE).
