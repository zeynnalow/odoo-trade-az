# TradeSystem (`odoo-trade-az`)

[![Odoo](https://img.shields.io/badge/Odoo-18.0-714B67?style=for-the-badge&logo=odoo&logoColor=white)](https://www.odoo.com/)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Docker Compose](https://img.shields.io/badge/Docker%20Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)](https://docs.docker.com/compose/)
[![Caddy](https://img.shields.io/badge/Caddy-HTTPS%20%2F%20Zstd-1F88C0?style=for-the-badge&logo=caddy&logoColor=white)](https://caddyserver.com/)
[![Oracle Cloud](https://img.shields.io/badge/Oracle%20Cloud-Ubuntu%2024.04-F80000?style=for-the-badge&logo=oracle&logoColor=white)](https://www.oracle.com/cloud/)

Production-deployed Odoo 18.0 ERP module and legacy migration toolkit tailored for Azerbaijani wholesale, retail, and physical goods distribution workflows.

---

## Live Production Demo

- **Main ERP Portal:** https://tradeapp-az.duckdns.org
  - **Demo Login:** `demo`
  - **Password:** `DemoTrade2026!`
  - *(Scoped recruiter account with full `TradeSystem`, Sales, and Inventory access; system administration and settings remain restricted.)*
- **Public Customer Order Tracking Portal:** https://tradeapp-az.duckdns.org/track

---

## System Architecture & DevOps Highlights

```text
Internet (HTTPS / HTTP/2 / HTTP/3)
   │
   ▼
Caddy Reverse Proxy (Let's Encrypt TLS + Zstd/Gzip compression)
   │  localhost:8069 (proxy_mode = True)
   ▼
Odoo 18.0 Container (Python 3.12, production caching, memory limits)
   │  db:5432
   ▼
PostgreSQL 16 Container (tuned shared_buffers / work_mem / effective_cache_size)
```

- **Containerized Deployment:** Multi-service `docker-compose.yml` running `odoo:18.0` and `postgres:16` with persistent named volumes (`pgdata`, `odoo-data`).
- **Caddy Reverse Proxy & TLS:** Automatic Let's Encrypt SSL provisioning and renewal for `tradeapp-az.duckdns.org`, `encode zstd gzip` compression for Odoo web bundles, and `X-Forwarded-*` header trust via `proxy_mode = True`.
- **PostgreSQL & Odoo Memory Tuning (1 GB RAM Cloud VM):**
  - PostgreSQL configured with `shared_buffers=128MB`, `work_mem=4MB`, `maintenance_work_mem=64MB`, and `effective_cache_size=256MB`.
  - Odoo configured with `workers = 0`, `limit_memory_soft = 536870912` (512 MB), `limit_memory_hard = 671088640` (640 MB), and `db_maxconn = 16`.
- **Linux Host Hardening & Kernel Tuning:** 3 GB swap space, persistent `fs.inotify.max_user_watches = 524288` sysctl configuration, and `iptables` rules exposing only required web/SSH ports.

---

## Core Features (`trade_system`)

- **Delivery Acceptance Act Lifecycle (`trade.delivery.acceptance` / `trade.delivery.acceptance.line`):**
  - Enforces a guarded 7-state workflow (`draft` → `confirmed` → `in_transit` → `delivered` → `accepted` → `done`, plus `cancelled` and reset-to-draft) with `mail.thread` and `mail.activity.mixin` audit chatter.
  - Generates sequential document numbers (`ACT/%(year)s/NNNN`) via `ir.sequence` upon confirmation and validates transition prerequisites (driver name & vehicle plate for transit, non-empty lines for acceptance).
  - Computes line subtotals (`quantity * unit_price`) and stored `amount_total` with `currency_id` support, guarded by role-based ACLs (`group_trade_user` without delete; `group_trade_manager` with full CRUD and CBAR sync access).
- **Azerbaijani Tax ID (VÖEN) Enforcement (`res.partner`):**
  - Extends `res.partner` with an indexed `voen` field backed by a PostgreSQL `voen_unique` constraint and `@api.constrains('voen')` validating exactly 10 digits ending in `1` (legal entities) or `2` (individuals).
- **Sales & Warehouse Integration (`sale.order`, `stock.picking`):**
  - Adds a **Create Acceptance Act** header action and **Acceptance Acts** smart button (`oe_stat_button`) on confirmed sales orders, pre-filling product lines and linking the active outgoing `stock.picking`.
  - Extends `stock.picking` with `driver_name`, `vehicle_plate`, and `acceptance_act_id`.
- **Formal QWeb PDF Report (`trade_system.action_report_acceptance_act`):**
  - Renders printable Delivery Acceptance Acts (*Qəbul-Təhvil Aktı*) built on `web.external_layout` with supplier/customer VÖEN blocks, transport metadata, itemized lines, monetary totals, and dual signature boxes.
- **Daily CBAR Exchange Rate Sync (`res.currency`):**
  - Automated `ir.cron` job and manual **Configuration → Sync CBAR Exchange Rates** action parsing `https://cbar.az/currencies/DD.MM.YYYY.xml` (`ValType[@Type="Xarici valyutalar"]`), converting nominal-scaled quotes to Odoo's inverse rate (`nominal / value`) with previous-day fallback on weekends/holidays.
- **Public Customer Tracking Portal (`/track`):**
  - CSRF-protected `website.layout` portal route (`auth='public'`) allowing customers to verify delivery status and dispatched item quantities using exact Act Number and 10-digit Partner VÖEN without exposing internal pricing or user data.
- **Legacy XML-RPC Migration & Localization:**
  - Idempotent CSV importer (`scripts/migrate_legacy_data.py`) deduplicating customers by `voen` and products by `default_code`.
  - Complete Azerbaijani (`az_AZ`) GNU gettext translation catalog (`i18n/az.po`, 204 entries).

---

## Project Structure

```text
odoo-trade-az/
├── docker-compose.yml                  # Production Odoo 18.0 + tuned PostgreSQL 16 services
├── odoo.conf                           # Server configuration template (replace CHANGE_ME before deploy)
├── LICENSE                             # GNU LGPL-3.0
├── README.md
├── addons/
│   └── trade_system/
│       ├── __init__.py
│       ├── __manifest__.py
│       ├── controllers/portal.py       # Public /track delivery lookup controller
│       ├── data/                       # CBAR cron job & ACT/YYYY/NNNN sequence
│       ├── i18n/                       # Azerbaijani (az_AZ) translations & POT template
│       ├── models/                     # Acceptance act, partner VÖEN, CBAR sync, SO & picking
│       ├── reports/                    # QWeb PDF Acceptance Act report & template
│       ├── security/                   # TradeSystem User/Manager groups & model ACLs
│       ├── static/description/         # Module icon
│       ├── tests/                      # 22 unit + HttpCase automated tests
│       └── views/                      # List/form/search views, menus & portal templates
└── scripts/
    ├── migrate_legacy_data.py          # Idempotent XML-RPC CSV importer
    ├── requirements.txt
    └── sample_data/                    # Sample customers.csv & products.csv
```

---

## Local Quick Start

### 1. Configure & Start Services

```bash
git clone https://github.com/zeynnalow/odoo-trade-az.git
cd odoo-trade-az
# Update admin_passwd in odoo.conf (replace CHANGE_ME) before exposing publicly
docker compose up -d
```

### 2. Initialize Database & Install `trade_system`

```bash
docker compose exec odoo odoo -d trade_db -i trade_system --stop-after-init
docker compose restart odoo
```

- **Backend:** http://localhost:8069/web/login (database: `trade_db`)
- **Public Tracking Portal:** http://localhost:8069/track

> **Note:** For local HTTP access without a reverse proxy, set `proxy_mode = False` in `odoo.conf` if needed.

### 3. Run Automated Tests

```bash
docker compose exec odoo odoo -d trade_db -u trade_system --test-tags /trade_system --http-port=8070 --stop-after-init --log-level=test
```

### 4. Import Sample Data & Enable Azerbaijani (`az_AZ`)

```bash
pip install -r scripts/requirements.txt
python scripts/migrate_legacy_data.py \
    --url http://localhost:8069 \
    --db trade_db \
    --user admin \
    --password admin \
    --data-dir scripts/sample_data

docker compose exec odoo odoo -d trade_db -u trade_system --load-language=az_AZ --stop-after-init
```

---

## License

Licensed under **LGPL-3.0**. See [LICENSE](LICENSE).
