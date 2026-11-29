# TradeSystem — Full Technical Specification

> **Module:** `trade_system` &nbsp;|&nbsp; **Repo:** `odoo-trade-az` &nbsp;|&nbsp; **Odoo:** 18.0 Community  
> **Author:** *(your name)* &nbsp;|&nbsp; **Target:** Odify (Odoo Gold Partner, Baku, Azerbaijan)

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Repository & Folder Structure](#2-repository--folder-structure)
3. [Docker Environment](#3-docker-environment)
4. [ORM Model Design](#4-orm-model-design)
5. [Security & Access Control](#5-security--access-control)
6. [Views & Menus](#6-views--menus)
7. [QWeb PDF Report](#7-qweb-pdf-report)
8. [CBAR Exchange Rate Integration](#8-cbar-exchange-rate-integration)
9. [Legacy Data Migration Script](#9-legacy-data-migration-script)
10. [Automated Tests](#10-automated-tests)
11. [Milestones & Execution Plan](#11-milestones--execution-plan)

---

## 1. Project Overview

### Business Problem

Azerbaijani businesses (retail, HoReCa, construction, logistics) need:

- **Formal delivery acceptance tracking** — a legally-required "Qəbul-Təhvil Aktı" (Acceptance Certificate / Waybill) must be signed by both parties when goods change hands. Standard Odoo has no native model for this.
- **VÖEN validation** — every partner's 10-digit Azerbaijani tax ID must be validated before invoices or deliveries can be issued.
- **Local currency rates** — the AZN exchange rate must be fetched daily from the Central Bank of Azerbaijan (CBAR) for multi-currency invoicing.
- **Legacy migration** — many local businesses migrate from 1C:Enterprise or Excel-based accounting; a reliable import pipeline is essential.

### What TradeSystem Does

| Capability | Implementation |
|---|---|
| Delivery & acceptance tracking | Custom `trade.delivery.acceptance` model with state machine, driver/vehicle info, linked to `sale.order` and `stock.picking` |
| VÖEN validation | `res.partner` inheritance with constrained `voen` field |
| Formal PDF document | QWeb report: **Qəbul-Təhvil Aktı** with header, lines, totals, signature blocks |
| AZN exchange rates | Scheduled `ir.cron` job fetching `cbar.az` daily XML, writing to `res.currency.rate` |
| Legacy data import | Standalone Python script using XML-RPC to import products + customers from CSV |
| Quality assurance | `TransactionCase` tests for all core logic |

---

## 2. Repository & Folder Structure

```
odoo-trade-az/                          ← Git root (your GitHub repo)
│
├── .gitignore                          ← Ignores ./odoo/**, *.pyc, __pycache__, .env, etc.
├── README.md                           ← Project overview, setup instructions, screenshots
├── PLAN.md                             ← This specification document
├── LICENSE                             ← LGPL-3.0 (Odoo Community standard)
│
├── docker-compose.yml                  ← Odoo 18 + PostgreSQL 16
├── odoo.conf                           ← Odoo server configuration
│
├── addons/                             ← Custom addons path mounted into Docker
│   └── trade_system/                   ← The custom module
│       ├── __init__.py
│       ├── __manifest__.py
│       │
│       ├── models/
│       │   ├── __init__.py
│       │   ├── res_partner.py          ← VÖEN field + validation
│       │   ├── delivery_acceptance.py  ← Main custom model
│       │   ├── sale_order.py           ← sale.order inheritance
│       │   └── stock_picking.py        ← stock.picking inheritance (driver/vehicle)
│       │
│       ├── views/
│       │   ├── res_partner_views.xml
│       │   ├── delivery_acceptance_views.xml
│       │   ├── sale_order_views.xml
│       │   ├── stock_picking_views.xml
│       │   └── menu_views.xml
│       │
│       ├── reports/
│       │   ├── acceptance_act_report.xml     ← ir.actions.report record
│       │   └── acceptance_act_template.xml   ← QWeb PDF template
│       │
│       ├── security/
│       │   ├── trade_system_groups.xml        ← Security groups
│       │   └── ir.model.access.csv            ← ACL rules
│       │
│       ├── data/
│       │   ├── sequence_data.xml              ← ir.sequence for acceptance act numbers
│       │   └── cron_data.xml                  ← ir.cron for CBAR rate sync
│       │
│       ├── tests/
│       │   ├── __init__.py
│       │   └── test_trade_system.py
│       │
│       └── static/
│           └── description/
│               └── icon.png                   ← 128×128 module icon
│
├── scripts/
│   ├── migrate_legacy_data.py                ← XML-RPC migration script
│   ├── requirements.txt                      ← openpyxl, etc.
│   └── sample_data/
│       ├── products.csv                      ← Sample legacy product data
│       └── customers.csv                     ← Sample legacy customer data
│
└── odoo/                               ← Shallow clone of odoo/odoo (branch 18.0)
    └── ...                             ← IGNORED by .gitignore
```

### Key `.gitignore` entries

```gitignore
# Odoo core (cloned for local reference only)
odoo/

# Python
*.pyc
__pycache__/
*.pyo
*.egg-info/

# IDE
.vscode/
.idea/

# Environment
.env
*.log

# OS
.DS_Store
Thumbs.db

# Docker volumes
pgdata/
odoo-data/
```

---

## 3. Docker Environment

### `docker-compose.yml`

```yaml
services:
  db:
    image: postgres:16
    environment:
      POSTGRES_USER: odoo
      POSTGRES_PASSWORD: odoo
      POSTGRES_DB: postgres
    volumes:
      - pgdata:/var/lib/postgresql/data
    ports:
      - "5432:5432"

  odoo:
    image: odoo:18.0
    depends_on:
      - db
    ports:
      - "8069:8069"
    volumes:
      - ./addons:/mnt/extra-addons
      - ./odoo.conf:/etc/odoo/odoo.conf
      - odoo-data:/var/lib/odoo
    command: ["--dev", "xml,reload"]

volumes:
  pgdata:
  odoo-data:
```

### `odoo.conf`

```ini
[options]
addons_path = /mnt/extra-addons,/usr/lib/python3/dist-packages/odoo/addons
admin_passwd = admin
db_host = db
db_port = 5432
db_user = odoo
db_password = odoo
db_name = trade_db
```

### Environment Verification

```bash
docker compose up -d
# Wait ~20s for init
curl -s -o /dev/null -w "%{http_code}" http://localhost:8069/web/login
# Expected: 200
```

---

## 4. ORM Model Design

### 4.1 `res.partner` (Inheritance — `_inherit`)

**File:** `models/res_partner.py`

| Field | Type | Attributes | Description |
|---|---|---|---|
| `voen` | `Char(10)` | `string="VÖEN"`, `index=True`, `copy=False` | Azerbaijani tax ID |

**Validation logic (Python constraint):**

```
@api.constrains('voen')
def _check_voen(self):
    for partner in self:
        if partner.voen:
            - Must be exactly 10 characters
            - Must be all digits (regex: ^[0-9]{10}$)
            - Last digit must be '1' (legal entity) or '2' (individual)
            - Raise ValidationError with bilingual message on failure
```

**SQL constraint:**

```python
_sql_constraints = [
    ('voen_unique', 'unique(voen)',
     'This VÖEN is already registered to another partner!'),
]
```

---

### 4.2 `trade.delivery.acceptance` (New Model — `_name`)

**File:** `models/delivery_acceptance.py`

This is the core business model — a formal acceptance document linking a sale order's delivery to a signed certificate.

#### Fields

| Field | Type | Attributes | Description |
|---|---|---|---|
| `name` | `Char` | `string="Akt №"`, `readonly=True`, `default='New'`, `copy=False` | Auto-sequence: `ACT/YYYY/NNNN` |
| `state` | `Selection` | see below | Workflow state |
| `date_act` | `Date` | `string="Akt tarixi"`, `default=fields.Date.today`, `required=True` | Document date |
| `date_delivery` | `Date` | `string="Təhvil tarixi"` | Actual delivery date |
| `sale_order_id` | `Many2one('sale.order')` | `string="Satış sifarişi"`, `ondelete='restrict'` | Source sale order |
| `picking_id` | `Many2one('stock.picking')` | `string="Çatdırılma"`, `ondelete='set null'` | Related delivery order |
| `partner_id` | `Many2one('res.partner')` | `string="Müştəri"`, `required=True` | Customer / recipient |
| `company_id` | `Many2one('res.company')` | `default=lambda self: self.env.company` | Issuing company |
| `driver_name` | `Char` | `string="Sürücü"` | Driver full name |
| `vehicle_plate` | `Char` | `string="Nömrə nişanı"` | Vehicle license plate |
| `line_ids` | `One2many('trade.delivery.acceptance.line', 'acceptance_id')` | `string="Məhsul sətirləri"` | Product lines |
| `amount_total` | `Float` | `compute='_compute_amount_total'`, `store=True` | Sum of line subtotals |
| `notes` | `Text` | `string="Qeydlər"` | Free-text notes |
| `sender_signature` | `Char` | `string="Təhvil verən"` | Sender name for signature block |
| `receiver_signature` | `Char` | `string="Qəbul edən"` | Receiver name for signature block |

#### State Machine

```
Selection values:
  'draft'       → "Qaralama"       (Draft)
  'confirmed'   → "Təsdiqlənib"    (Confirmed)
  'in_transit'  → "Yolda"          (In Transit)
  'delivered'   → "Çatdırılıb"     (Delivered)
  'accepted'    → "Qəbul edilib"   (Accepted)
  'done'        → "Tamamlandı"     (Done)
  'cancelled'   → "Ləğv edilib"    (Cancelled)
```

**State transitions (button methods):**

| Method | From → To | Business Rule |
|---|---|---|
| `action_confirm()` | draft → confirmed | Assigns sequence number if `name == 'New'` |
| `action_send_transit()` | confirmed → in_transit | Requires `driver_name` and `vehicle_plate` |
| `action_deliver()` | in_transit → delivered | Sets `date_delivery = fields.Date.today()` |
| `action_accept()` | delivered → accepted | Requires at least one line |
| `action_done()` | accepted → done | Final state, no further edits |
| `action_cancel()` | draft/confirmed → cancelled | — |
| `action_reset_draft()` | cancelled → draft | Allows re-use |

#### Computed Fields

```python
@api.depends('line_ids.subtotal')
def _compute_amount_total(self):
    for rec in self:
        rec.amount_total = sum(rec.line_ids.mapped('subtotal'))
```

#### Sequence

**File:** `data/sequence_data.xml`

```xml
<record id="seq_delivery_acceptance" model="ir.sequence">
    <field name="name">Delivery Acceptance Act</field>
    <field name="code">trade.delivery.acceptance</field>
    <field name="prefix">ACT/%(year)s/</field>
    <field name="padding">4</field>
    <field name="number_next">1</field>
    <field name="number_increment">1</field>
</record>
```

---

### 4.3 `trade.delivery.acceptance.line` (New Model)

**File:** `models/delivery_acceptance.py` (same file, second class)

| Field | Type | Attributes | Description |
|---|---|---|---|
| `acceptance_id` | `Many2one('trade.delivery.acceptance')` | `ondelete='cascade'`, `required=True` | Parent document |
| `product_id` | `Many2one('product.product')` | `string="Məhsul"`, `required=True` | Product |
| `description` | `Char` | `string="Təsvir"` | Line description (auto-filled from product) |
| `quantity` | `Float` | `string="Miqdar"`, `default=1.0` | Quantity |
| `uom_id` | `Many2one('uom.uom')` | `string="Ölçü vahidi"` | Unit of measure |
| `unit_price` | `Float` | `string="Qiymət"` | Unit price |
| `subtotal` | `Float` | `compute='_compute_subtotal'`, `store=True`, `string="Cəmi"` | quantity × unit_price |

```python
@api.depends('quantity', 'unit_price')
def _compute_subtotal(self):
    for line in self:
        line.subtotal = line.quantity * line.unit_price

@api.onchange('product_id')
def _onchange_product_id(self):
    if self.product_id:
        self.description = self.product_id.name
        self.unit_price = self.product_id.list_price
        self.uom_id = self.product_id.uom_id
```

---

### 4.4 `sale.order` (Inheritance — `_inherit`)

**File:** `models/sale_order.py`

| Field | Type | Attributes | Description |
|---|---|---|---|
| `acceptance_act_ids` | `One2many('trade.delivery.acceptance', 'sale_order_id')` | `string="Qəbul aktları"` | Linked acceptance acts |
| `acceptance_act_count` | `Integer` | `compute='_compute_acceptance_act_count'` | Smart button counter |

**Methods:**

```python
def _compute_acceptance_act_count(self):
    for order in self:
        order.acceptance_act_count = len(order.acceptance_act_ids)

def action_view_acceptance_acts(self):
    """Smart button action to view linked acceptance acts."""
    # Returns ir.actions.act_window for trade.delivery.acceptance
    # filtered by current sale order

def action_create_acceptance_act(self):
    """Button to create a new acceptance act pre-filled from this SO."""
    # Creates trade.delivery.acceptance with:
    #   - sale_order_id = self.id
    #   - partner_id = self.partner_id.id
    #   - line_ids populated from self.order_line
    # Returns form view action for the new record
```

---

### 4.5 `stock.picking` (Inheritance — `_inherit`)

**File:** `models/stock_picking.py`

| Field | Type | Attributes | Description |
|---|---|---|---|
| `driver_name` | `Char` | `string="Sürücü"` | Driver name for this delivery |
| `vehicle_plate` | `Char` | `string="Nömrə nişanı"` | Vehicle plate number |
| `acceptance_act_id` | `Many2one('trade.delivery.acceptance')` | `string="Qəbul aktı"` | Linked acceptance act |

---

### 4.6 Entity Relationship Diagram

```mermaid
erDiagram
    SALE_ORDER ||--o{ DELIVERY_ACCEPTANCE : "has"
    DELIVERY_ACCEPTANCE ||--|{ ACCEPTANCE_LINE : "contains"
    DELIVERY_ACCEPTANCE }o--|| RES_PARTNER : "customer"
    DELIVERY_ACCEPTANCE }o--o| STOCK_PICKING : "delivery"
    ACCEPTANCE_LINE }o--|| PRODUCT_PRODUCT : "product"
    ACCEPTANCE_LINE }o--o| UOM_UOM : "unit"
    RES_PARTNER ||--|| RES_PARTNER : "has VOEN"
    STOCK_PICKING }o--o| DELIVERY_ACCEPTANCE : "linked act"

    SALE_ORDER {
        int id PK
        Many2one partner_id FK
        One2many acceptance_act_ids
    }

    DELIVERY_ACCEPTANCE {
        int id PK
        char name "ACT/YYYY/NNNN"
        selection state
        date date_act
        date date_delivery
        Many2one sale_order_id FK
        Many2one picking_id FK
        Many2one partner_id FK
        char driver_name
        char vehicle_plate
        float amount_total
    }

    ACCEPTANCE_LINE {
        int id PK
        Many2one acceptance_id FK
        Many2one product_id FK
        float quantity
        float unit_price
        float subtotal
    }

    RES_PARTNER {
        int id PK
        char name
        char voen "10-digit tax ID"
    }

    STOCK_PICKING {
        int id PK
        char driver_name
        char vehicle_plate
        Many2one acceptance_act_id FK
    }
```

---

## 5. Security & Access Control

### 5.1 Security Groups

**File:** `security/trade_system_groups.xml`

```xml
<odoo>
    <record id="module_category_trade_system" model="ir.module.category">
        <field name="name">TradeSystem</field>
        <field name="sequence">100</field>
    </record>

    <record id="group_trade_user" model="res.groups">
        <field name="name">User</field>
        <field name="category_id" ref="module_category_trade_system"/>
        <field name="implied_ids" eval="[(4, ref('base.group_user'))]"/>
    </record>

    <record id="group_trade_manager" model="res.groups">
        <field name="name">Manager</field>
        <field name="category_id" ref="module_category_trade_system"/>
        <field name="implied_ids" eval="[(4, ref('group_trade_user'))]"/>
    </record>
</odoo>
```

### 5.2 Access Control List

**File:** `security/ir.model.access.csv`

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_delivery_acceptance_user,trade.delivery.acceptance.user,model_trade_delivery_acceptance,group_trade_user,1,1,1,0
access_delivery_acceptance_manager,trade.delivery.acceptance.manager,model_trade_delivery_acceptance,group_trade_manager,1,1,1,1
access_delivery_acceptance_line_user,trade.delivery.acceptance.line.user,model_trade_delivery_acceptance_line,group_trade_user,1,1,1,0
access_delivery_acceptance_line_manager,trade.delivery.acceptance.line.manager,model_trade_delivery_acceptance_line,group_trade_manager,1,1,1,1
```

> [!IMPORTANT]
> Users can create and edit acceptance acts but cannot delete them. Only Managers can delete.

---

## 6. Views & Menus

### 6.1 `delivery_acceptance_views.xml`

**Form view** — full document layout:

- **Header:** Status bar with `state` widget + action buttons (Confirm, Send Transit, Deliver, Accept, Done, Cancel, Reset Draft) with visibility controlled by `invisible` attribute based on `state`.
- **Sheet:**
  - `name` (read-only) + `date_act` + `state`
  - Group 1: `partner_id`, `sale_order_id`, `picking_id`
  - Group 2: `driver_name`, `vehicle_plate`, `date_delivery`
  - Notebook tab "Məhsullar": `line_ids` as editable list (product_id, description, quantity, uom_id, unit_price, subtotal)
  - Notebook tab "Əlavə məlumat": `notes`, `sender_signature`, `receiver_signature`
  - Footer: `amount_total` (monetary widget)

**List view:**

| Column | Widget |
|---|---|
| `name` | — |
| `date_act` | — |
| `partner_id` | — |
| `driver_name` | — |
| `amount_total` | monetary |
| `state` | badge (decoration) |

**Search view:**

- Filter by state: Draft, Confirmed, In Transit, Delivered, Accepted, Done
- Group by: Partner, Date, State

### 6.2 `res_partner_views.xml`

Inherit `base.view_partner_form` to add `voen` field after the `vat` field inside the partner form.

### 6.3 `sale_order_views.xml`

Inherit `sale.view_order_form` to add:
- Smart button showing `acceptance_act_count` with icon
- Button "Qəbul aktı yarat" (Create Acceptance Act) in the form header

### 6.4 `stock_picking_views.xml`

Inherit `stock.view_picking_form` to add `driver_name` and `vehicle_plate` fields.

### 6.5 `menu_views.xml`

```
TradeSystem (root menu)
├── Qəbul Aktları (Acceptance Acts)
│   ├── All Acceptance Acts (list/form)
│   └── Create New (form action)
└── Konfiqurasiya (Configuration)
    └── (future: settings, etc.)
```

---

## 7. QWeb PDF Report

### 7.1 Report Action

**File:** `reports/acceptance_act_report.xml`

```xml
<record id="action_report_acceptance_act" model="ir.actions.report">
    <field name="name">Qəbul-Təhvil Aktı</field>
    <field name="model">trade.delivery.acceptance</field>
    <field name="report_type">qweb-pdf</field>
    <field name="report_name">trade_system.report_acceptance_act</field>
    <field name="report_file">trade_system.report_acceptance_act</field>
    <field name="print_report_name">'Qəbul-Təhvil Aktı - %s' % (object.name)</field>
    <field name="binding_model_id" ref="model_trade_delivery_acceptance"/>
    <field name="binding_type">report</field>
</record>
```

### 7.2 QWeb Template

**File:** `reports/acceptance_act_template.xml`

**Template ID:** `trade_system.report_acceptance_act`

**Layout specification:**

```
┌──────────────────────────────────────────────────────────┐
│  [Company Logo]        QƏBUL-TƏHVİL AKTI               │
│                        Akt № ACT/2026/0001               │
│                        Tarix: 29.11.2026                 │
├──────────────────────────────────────────────────────────┤
│  TƏHVİL VERƏN (Sender)      │  QƏBUL EDƏN (Receiver)   │
│  Company Name                │  Partner Name             │
│  VÖEN: 1234567891            │  VÖEN: 9876543212         │
│  Address                     │  Address                  │
├──────────────────────────────────────────────────────────┤
│  Sürücü: John Doe            Nömrə: 10-AB-123           │
├──────────────────────────────────────────────────────────┤
│  № │ Məhsul   │ Ölçü │ Miqdar │ Qiymət  │ Cəmi        │
│  1 │ Widget A │ ədəd │ 100    │ 5.00    │ 500.00      │
│  2 │ Widget B │ kq   │ 50     │ 12.00   │ 600.00      │
│────┼──────────┼──────┼────────┼─────────┼─────────────│
│                               │ ÜMUMİ CƏMİ: 1,100.00   │
├──────────────────────────────────────────────────────────┤
│  Qeydlər: ...                                           │
├──────────────────────────────────────────────────────────┤
│  Təhvil verən:               │  Qəbul edən:             │
│  _______________             │  _______________          │
│  (name)                      │  (name)                   │
│  Tarix: __________           │  Tarix: __________        │
│  M.Y.  (stamp area)         │  M.Y.  (stamp area)       │
└──────────────────────────────────────────────────────────┘
```

**Technical implementation details:**

- Wrap in `<t t-call="web.html_container">` → `<t t-foreach="docs" t-as="o">` → `<t t-call="web.external_layout">`
- Use `<div class="page">` as the main content container
- Table for lines: `class="table table-sm o_main_table"`
- Use `t-field` for all data fields (inherits formatting)
- Use `t-esc` for computed display values where needed
- Signature blocks use CSS borders: `border-bottom: 1px solid #000; width: 200px;`
- "M.Y." (Möhür yeri / Stamp area) rendered as a dashed-border box

---

## 8. CBAR Exchange Rate Integration

### 8.1 Architecture

```mermaid
sequenceDiagram
    participant Cron as ir.cron (Daily)
    participant Model as res.currency (method)
    participant CBAR as cbar.az XML Feed
    participant DB as res.currency.rate

    Cron->>Model: _cron_update_cbar_rates()
    Model->>CBAR: GET https://cbar.az/currencies/DD.MM.YYYY.xml
    alt Success (HTTP 200)
        CBAR-->>Model: XML response
        Model->>Model: Parse XML (xml.etree.ElementTree)
        loop Each <Valute> in "Xarici valyutalar"
            Model->>DB: Create/update res.currency.rate
        end
        Model->>Model: Log success
    else Failure (timeout / HTTP error / parse error)
        Model->>Model: Log warning via _logger
        Model->>Model: Retry with yesterday's date (1 fallback attempt)
    end
```

### 8.2 Implementation — `res.currency` Inheritance

**File:** `models/res_currency.py` (add to models)

Add a method on `res.currency`:

```python
class ResCurrency(models.Model):
    _inherit = 'res.currency'

    def _cron_update_cbar_rates(self):
        """Scheduled action: fetch daily AZN rates from CBAR."""
        url_template = "https://cbar.az/currencies/{}.xml"
        today = fields.Date.today()
        date_str = today.strftime("%d.%m.%Y")
        url = url_template.format(date_str)

        try:
            response = requests.get(url, timeout=15)
            response.raise_for_status()
            self._parse_and_store_cbar_rates(response.content, today)
        except Exception as e:
            _logger.warning("CBAR rate fetch failed for %s: %s", date_str, e)
            # Fallback: try yesterday
            yesterday = today - timedelta(days=1)
            yesterday_str = yesterday.strftime("%d.%m.%Y")
            fallback_url = url_template.format(yesterday_str)
            try:
                response = requests.get(fallback_url, timeout=15)
                response.raise_for_status()
                self._parse_and_store_cbar_rates(response.content, today)
            except Exception as e2:
                _logger.error("CBAR fallback also failed: %s", e2)

    def _parse_and_store_cbar_rates(self, xml_content, rate_date):
        """Parse CBAR XML and write rates to res.currency.rate."""
        root = ET.fromstring(xml_content)
        Currency = self.env['res.currency']
        Rate = self.env['res.currency.rate']
        company = self.env.company

        for val_type in root.findall('ValType'):
            if val_type.get('Type') != 'Xarici valyutalar':
                continue
            for valute in val_type.findall('Valute'):
                code = valute.get('Code')          # e.g. "USD"
                nominal_text = valute.find('Nominal').text  # e.g. "1" or "100"
                value_text = valute.find('Value').text      # e.g. "1.7"

                nominal = float(nominal_text.replace(' ', '').replace('t.u.', '1'))
                value = float(value_text)

                # Odoo stores rate as: 1 company_currency = rate × foreign_currency
                # CBAR gives: <nominal> foreign_currency = <value> AZN
                # So: 1 foreign_currency = value / nominal AZN
                # Odoo rate = 1 / (value / nominal) = nominal / value
                currency = Currency.search([('name', '=', code)], limit=1)
                if not currency:
                    continue

                rate_value = nominal / value  # inverse for Odoo

                existing = Rate.search([
                    ('currency_id', '=', currency.id),
                    ('company_id', '=', company.id),
                    ('name', '=', rate_date),
                ], limit=1)

                if existing:
                    existing.write({'rate': rate_value})
                else:
                    Rate.create({
                        'currency_id': currency.id,
                        'company_id': company.id,
                        'name': rate_date,
                        'rate': rate_value,
                    })
        _logger.info("CBAR rates updated for %s", rate_date)
```

> [!IMPORTANT]
> **Rate conversion logic:** CBAR provides rates as "X AZN per N units of foreign currency." Odoo expects the inverse rate. Assuming AZN is the company currency, the formula is: `odoo_rate = nominal / cbar_value`.

### 8.3 Cron Job

**File:** `data/cron_data.xml`

```xml
<record id="cron_cbar_rate_sync" model="ir.cron">
    <field name="name">CBAR: Update AZN Exchange Rates</field>
    <field name="model_id" ref="base.model_res_currency"/>
    <field name="state">code</field>
    <field name="code">model._cron_update_cbar_rates()</field>
    <field name="interval_number">1</field>
    <field name="interval_type">days</field>
    <field name="active">True</field>
</record>
```

### 8.4 Manual Trigger

Add a button in the Settings or a wizard that calls `_cron_update_cbar_rates()` manually for ad-hoc refreshes.

---

## 9. Legacy Data Migration Script

### 9.1 Architecture

**File:** `scripts/migrate_legacy_data.py`

Standalone Python 3 script (not an Odoo module) that uses XML-RPC to connect to a running Odoo instance and import data.

```mermaid
flowchart LR
    A["CSV/Excel Files"] --> B["migrate_legacy_data.py"]
    B --> C["XML-RPC\n(xmlrpc/2/common)\n(xmlrpc/2/object)"]
    C --> D["Odoo 18\n(trade_db)"]
```

### 9.2 Sample Data Files

**`scripts/sample_data/products.csv`:**

```csv
name,default_code,list_price,type,categ_name,barcode
"Çay dəsti (12 nəfərlik)",PROD-001,45.00,consu,All,8680001234567
"Dəmir boru DN50",PROD-002,12.50,consu,All,8680001234568
"Sement M400 (50kq)",PROD-003,8.90,consu,All,8680001234569
"Pambıq parça (1m)",PROD-004,6.75,consu,All,8680001234570
"Ofis stulu (erqonomik)",PROD-005,320.00,consu,All,8680001234571
```

**`scripts/sample_data/customers.csv`:**

```csv
name,voen,phone,email,street,city,is_company
"Azər Ticarət MMC",1234567891,+994501234567,info@azertrade.az,"Nizami küç. 42",Bakı,True
"Caspian Logistics LLC",2345678912,+994502345678,ops@casplog.az,"H.Əliyev pr. 100",Bakı,True
"Nərgiz İsmayılova",3456789012,+994503456789,nargiz@mail.az,"28 May küç. 15",Gəncə,False
"BakıStroy MMC",4567890121,+994504567890,info@bakistry.az,"Atatürk pr. 55",Bakı,True
"Şirvan Food HoReCa",5678901232,+994505678901,order@shirvanfood.az,"Heydər Əliyev pr. 7",Şirvan,True
```

### 9.3 Script Structure

```python
#!/usr/bin/env python3
"""
Legacy Data Migration Script for TradeSystem
Imports products and customers from CSV into Odoo 18 via XML-RPC.

Usage:
    python migrate_legacy_data.py --url http://localhost:8069 \
        --db trade_db --user admin --password admin
"""

import argparse
import csv
import xmlrpc.client
import sys
import logging

# 1. Parse CLI arguments (url, db, user, password, data_dir)
# 2. Authenticate via xmlrpc/2/common → authenticate()
# 3. Import customers:
#    - Read customers.csv
#    - For each row: check if partner exists (search by voen)
#    - If not exists: create via execute_kw('res.partner', 'create', ...)
#    - Set voen, phone, email, street, city, is_company
#    - Log success/skip/error per row
# 4. Import products:
#    - Read products.csv
#    - For each row: check if product exists (search by default_code)
#    - If not exists: create via execute_kw('product.template', 'create', ...)
#    - Set name, default_code, list_price, type, barcode
#    - Log success/skip/error per row
# 5. Print summary: created, skipped, errors
```

### 9.4 Key Design Decisions

| Decision | Rationale |
|---|---|
| Use `product.template` not `product.product` | Templates are the user-facing entity; variants are auto-created |
| Check for duplicates before creating | Idempotent — safe to run multiple times |
| Search by `default_code` for products | Unique internal reference is the natural key |
| Search by `voen` for customers | VÖEN is the unique business identifier |
| Use `argparse` for CLI config | No hard-coded credentials |
| Log with Python `logging` | Structured output for debugging |

### 9.5 `scripts/requirements.txt`

```
openpyxl>=3.1.0
```

> [!NOTE]
> `openpyxl` is included in case Excel `.xlsx` files are used. The core CSV import uses only the standard library.

---

## 10. Automated Tests

### 10.1 Test File

**File:** `tests/__init__.py`

```python
from . import test_trade_system
```

**File:** `tests/test_trade_system.py`

### 10.2 Test Cases

All tests inherit from `odoo.tests.common.TransactionCase`.

#### Class: `TestVoenValidation`

| Test Method | Description | Assertion |
|---|---|---|
| `test_valid_voen_legal_entity` | Create partner with valid 10-digit VÖEN ending in `1` | No error raised |
| `test_valid_voen_individual` | Create partner with valid 10-digit VÖEN ending in `2` | No error raised |
| `test_invalid_voen_too_short` | Create partner with 9-digit VÖEN | `ValidationError` raised |
| `test_invalid_voen_too_long` | Create partner with 11-digit VÖEN | `ValidationError` raised |
| `test_invalid_voen_non_numeric` | Create partner with alphabetic characters | `ValidationError` raised |
| `test_invalid_voen_bad_last_digit` | Create partner with VÖEN ending in `5` | `ValidationError` raised |
| `test_voen_uniqueness` | Create two partners with the same VÖEN | `IntegrityError` or `ValidationError` raised |
| `test_empty_voen_allowed` | Create partner with no VÖEN | No error (field is optional) |

#### Class: `TestDeliveryAcceptance`

| Test Method | Description | Assertion |
|---|---|---|
| `test_create_acceptance_act` | Create a basic acceptance act in draft state | `state == 'draft'`, `name == 'New'` |
| `test_confirm_assigns_sequence` | Confirm an act | `state == 'confirmed'`, `name` starts with `ACT/` |
| `test_full_state_flow` | Walk through draft → confirmed → in_transit → delivered → accepted → done | Each state transition succeeds |
| `test_transit_requires_driver` | Try to send to transit without driver info | `UserError` raised |
| `test_accept_requires_lines` | Try to accept with no product lines | `UserError` raised |
| `test_amount_total_computation` | Create act with 2 lines, verify `amount_total` | Sum equals expected |
| `test_cancel_and_reset` | Cancel an act, then reset to draft | Both transitions succeed |

#### Class: `TestSaleOrderIntegration`

| Test Method | Description | Assertion |
|---|---|---|
| `test_create_act_from_sale_order` | Call `action_create_acceptance_act()` on an SO | Acceptance act created with correct partner and lines |
| `test_smart_button_count` | Create 2 acts for one SO | `acceptance_act_count == 2` |

#### Class: `TestCbarRateParsing`

| Test Method | Description | Assertion |
|---|---|---|
| `test_parse_valid_xml` | Feed a sample CBAR XML string to `_parse_and_store_cbar_rates()` | `res.currency.rate` records created for USD, EUR |
| `test_parse_handles_nominal_100` | XML with `<Nominal>100</Nominal>` (e.g., KRW) | Rate correctly divided by 100 |

### 10.3 Running Tests

```bash
# Inside the Odoo container:
odoo --test-enable --stop-after-init \
     -d trade_db_test \
     -i trade_system \
     --addons-path=/mnt/extra-addons,/usr/lib/python3/dist-packages/odoo/addons

# Or via docker compose:
docker compose exec odoo odoo \
    --test-enable --stop-after-init \
    -d trade_db_test \
    -i trade_system
```

---

## 11. Milestones & Execution Plan

> [!TIP]
> Each milestone is designed to be independently verifiable. Complete every verification step before committing.

---

### Milestone 0 — Repository & Docker Environment

**Goal:** Bootable Odoo 18 instance running in Docker with an empty custom addons directory.

**Tasks:**

1. Create the project directory `odoo-trade-az/`
2. Initialize Git: `git init`, create `.gitignore`
3. Shallow-clone Odoo 18.0 Community:
   ```bash
   git clone --depth 1 --branch 18.0 https://github.com/odoo/odoo.git odoo
   ```
4. Create `docker-compose.yml` (§3)
5. Create `odoo.conf` (§3)
6. Create empty `addons/` directory with a `.gitkeep`
7. Create initial `README.md` with project title and setup instructions
8. Copy `PLAN.md` into the repo root

**Verification:**

```bash
docker compose up -d
# Wait for services to be healthy
curl -s -o /dev/null -w "%{http_code}" http://localhost:8069/web/login
# → Expected: 200
docker compose logs odoo | grep "HTTP Adapters" # Confirms Odoo started
docker compose down
```

**Git:**

```bash
git add -A
git commit -m "M0: Repository scaffold and Docker environment"
git remote add origin https://github.com/<user>/odoo-trade-az.git
git push -u origin main
```

---

### Milestone 1 — Module Scaffold & VÖEN Validation

**Goal:** Installable `trade_system` module with VÖEN field on `res.partner`.

**Tasks:**

1. Create the full `addons/trade_system/` directory structure
2. Write `__manifest__.py`:
   ```python
   {
       'name': 'TradeSystem',
       'version': '18.0.1.0.0',
       'category': 'Sales',
       'summary': 'Trade management with delivery acceptance for Azerbaijan',
       'description': '...',
       'author': '<your name>',
       'website': '',
       'license': 'LGPL-3',
       'depends': ['sale_management', 'stock', 'contacts'],
       'data': [
           'security/trade_system_groups.xml',
           'security/ir.model.access.csv',
           'views/res_partner_views.xml',
       ],
       'installable': True,
       'application': True,
       'auto_install': False,
   }
   ```
3. Write `models/__init__.py` importing `res_partner`
4. Write `models/res_partner.py` with VÖEN field, `@api.constrains`, and `_sql_constraints` (§4.1)
5. Write `security/trade_system_groups.xml` (§5.1) — just the groups, ACL will be expanded later
6. Write `security/ir.model.access.csv` — initially just the partner access (default via base)
7. Write `views/res_partner_views.xml` — inherit partner form, add `voen` field
8. Add a 128×128 `icon.png` in `static/description/`

**Verification:**

```bash
docker compose up -d
docker compose exec odoo odoo -d trade_db -i trade_system --stop-after-init
# → Module installs without errors
# Then in browser at http://localhost:8069:
#   1. Go to Contacts → open any contact → see VÖEN field
#   2. Enter invalid VÖEN (e.g., "123") → save → see ValidationError
#   3. Enter valid VÖEN (e.g., "1234567891") → save → success
docker compose down
```

**Git:**

```bash
git add -A
git commit -m "M1: Module scaffold with VÖEN validation on res.partner"
git push origin main
```

---

### Milestone 2 — Delivery Acceptance Model & Views

**Goal:** Fully functional `trade.delivery.acceptance` model with form/list/search views, state machine, and menus.

**Tasks:**

1. Write `models/delivery_acceptance.py` (§4.2 + §4.3):
   - `TradeDeliveryAcceptance` class with all fields and state machine methods
   - `TradeDeliveryAcceptanceLine` class with computed subtotal and onchange
2. Update `models/__init__.py` to import `delivery_acceptance`
3. Write `data/sequence_data.xml` (§4.2)
4. Write `views/delivery_acceptance_views.xml` (§6.1):
   - Form view with statusbar, buttons, notebook tabs
   - List view with badges
   - Search view with filters and group-by
5. Write `views/menu_views.xml` (§6.5):
   - Root menu, action, and sub-menus
6. Update `security/ir.model.access.csv` with ACL for both new models (§5.2)
7. Update `__manifest__.py` → add new files to `'data'` list (order: security first, then data, then views)

**Verification:**

```bash
docker compose up -d
docker compose exec odoo odoo -d trade_db -u trade_system --stop-after-init
# In browser:
#   1. See "TradeSystem" in top app menu
#   2. Create a new Acceptance Act → fill partner, add lines → verify subtotal/total
#   3. Click Confirm → verify sequence number assigned (ACT/2026/0001)
#   4. Walk through full state flow to "Done"
#   5. Try Send Transit without driver → verify UserError
#   6. Try Accept with no lines → verify UserError
docker compose down
```

**Git:**

```bash
git add -A
git commit -m "M2: Delivery Acceptance model, state machine, views, and menus"
git push origin main
```

---

### Milestone 3 — Sale Order & Stock Picking Integration

**Goal:** Create acceptance acts directly from confirmed sale orders; driver/vehicle on stock pickings.

**Tasks:**

1. Write `models/sale_order.py` (§4.4):
   - `acceptance_act_ids`, `acceptance_act_count`
   - `action_view_acceptance_acts()` — smart button
   - `action_create_acceptance_act()` — creates act with lines from SO
2. Write `models/stock_picking.py` (§4.5):
   - `driver_name`, `vehicle_plate`, `acceptance_act_id`
3. Update `models/__init__.py` to import both
4. Write `views/sale_order_views.xml` (§6.3):
   - Inherit form: smart button + create button
5. Write `views/stock_picking_views.xml` (§6.4):
   - Inherit form: driver/vehicle fields
6. Update `__manifest__.py` → add new view files

**Verification:**

```bash
docker compose up -d
docker compose exec odoo odoo -d trade_db -u trade_system --stop-after-init
# In browser:
#   1. Create a Sale Order with 2 product lines → Confirm
#   2. Click "Create Acceptance Act" → verify new act with correct partner + lines
#   3. Go back to SO → verify smart button shows "1"
#   4. Go to Inventory → Delivery Orders → verify driver/vehicle fields visible
docker compose down
```

**Git:**

```bash
git add -A
git commit -m "M3: Sale Order and Stock Picking integration with acceptance acts"
git push origin main
```

---

### Milestone 4 — QWeb PDF Report

**Goal:** Print-ready PDF "Qəbul-Təhvil Aktı" downloadable from the acceptance act form.

**Tasks:**

1. Write `reports/acceptance_act_report.xml` (§7.1):
   - `ir.actions.report` record bound to `trade.delivery.acceptance`
2. Write `reports/acceptance_act_template.xml` (§7.2):
   - Full QWeb template with:
     - Company header with logo
     - Document title and number
     - Sender / Receiver info blocks with VÖEN
     - Driver and vehicle info
     - Product lines table with headers
     - Total amount row
     - Notes section
     - Dual signature blocks with "M.Y." stamp areas
3. Update `__manifest__.py` → add report files to `'data'`

**Verification:**

```bash
docker compose up -d
docker compose exec odoo odoo -d trade_db -u trade_system --stop-after-init
# In browser:
#   1. Open an existing Acceptance Act (or create one with lines)
#   2. Click Print → "Qəbul-Təhvil Aktı"
#   3. Verify PDF downloads with:
#      - Company logo and name
#      - Correct act number and date
#      - Partner details with VÖEN
#      - Item lines with quantities and prices
#      - Correct total
#      - Signature blocks at bottom
#   4. Test HTML preview: /report/html/trade_system.report_acceptance_act/<id>
docker compose down
```

**Git:**

```bash
git add -A
git commit -m "M4: QWeb PDF report — Qəbul-Təhvil Aktı"
git push origin main
```

---

### Milestone 5 — CBAR Exchange Rate Integration

**Goal:** Automated daily AZN exchange rate sync from Central Bank of Azerbaijan.

**Tasks:**

1. Write `models/res_currency.py` (§8.2):
   - `_cron_update_cbar_rates()` method
   - `_parse_and_store_cbar_rates()` helper
   - Fallback logic for weekends/holidays
   - Proper logging with `_logger`
2. Update `models/__init__.py` to import `res_currency`
3. Write `data/cron_data.xml` (§8.3):
   - Daily cron job
4. Update `__manifest__.py`:
   - Add `cron_data.xml` to `'data'`
   - Add `'base'` to `'depends'` if not already (it's implied by others)
5. *(Optional)* Add a manual trigger button in a simple settings wizard or directly callable from the technical menu

**Verification:**

```bash
docker compose up -d
docker compose exec odoo odoo -d trade_db -u trade_system --stop-after-init
# In browser:
#   1. Go to Settings → Technical → Scheduled Actions
#   2. Find "CBAR: Update AZN Exchange Rates"
#   3. Click "Run Manually" (or use shell):
docker compose exec odoo odoo shell -d trade_db <<'EOF'
env['res.currency']._cron_update_cbar_rates()
rates = env['res.currency.rate'].search([])
for r in rates:
    print(f"{r.currency_id.name}: {r.rate} on {r.name}")
env.cr.commit()
EOF
#   4. Verify rates exist for USD, EUR, GBP, etc.
#   5. Check Odoo logs for "CBAR rates updated" message
docker compose down
```

> [!WARNING]
> This milestone requires network access from the Docker container. Ensure no firewall blocks outbound HTTPS to `cbar.az`. The `--dev` flag should not interfere.

**Git:**

```bash
git add -A
git commit -m "M5: CBAR exchange rate sync with ir.cron and fallback"
git push origin main
```

---

### Milestone 6 — Legacy Data Migration Script

**Goal:** Working Python script that imports sample products and customers into Odoo via XML-RPC.

**Tasks:**

1. Create `scripts/sample_data/products.csv` (§9.2)
2. Create `scripts/sample_data/customers.csv` (§9.2)
3. Write `scripts/migrate_legacy_data.py` (§9.3):
   - CLI argument parsing (url, db, user, password, data-dir)
   - XML-RPC authentication
   - `import_customers()` function:
     - Read CSV → for each row → search by `voen` → create if not exists
   - `import_products()` function:
     - Read CSV → for each row → search by `default_code` → create if not exists
   - Summary printout (created / skipped / errors)
   - Proper error handling and logging
4. Create `scripts/requirements.txt`

**Verification:**

```bash
docker compose up -d
# Install script dependencies (host machine):
pip install -r scripts/requirements.txt

# Run migration:
python scripts/migrate_legacy_data.py \
    --url http://localhost:8069 \
    --db trade_db \
    --user admin \
    --password admin \
    --data-dir scripts/sample_data

# Expected output:
#   Authenticated as admin (uid=2)
#   --- Importing Customers ---
#   [CREATE] Azər Ticarət MMC (VÖEN: 1234567891)
#   [CREATE] Caspian Logistics LLC (VÖEN: 2345678912)
#   ...
#   --- Importing Products ---
#   [CREATE] Çay dəsti (12 nəfərlik) (PROD-001)
#   [CREATE] Dəmir boru DN50 (PROD-002)
#   ...
#   === Summary ===
#   Customers: 5 created, 0 skipped, 0 errors
#   Products:  5 created, 0 skipped, 0 errors

# Run again → verify all skipped (idempotent):
python scripts/migrate_legacy_data.py \
    --url http://localhost:8069 --db trade_db --user admin --password admin \
    --data-dir scripts/sample_data
# Expected: 0 created, 5 skipped for each

# Verify in browser:
#   1. Contacts → search "Azər" → see imported customer with VÖEN
#   2. Inventory → Products → search "PROD-001" → see imported product
docker compose down
```

**Git:**

```bash
git add -A
git commit -m "M6: Legacy data migration script (CSV → Odoo via XML-RPC)"
git push origin main
```

---

### Milestone 7 — Automated Tests

**Goal:** Full test suite covering VÖEN validation, state machine, integration, and CBAR parsing.

**Tasks:**

1. Write `tests/__init__.py`
2. Write `tests/test_trade_system.py` (§10.2):
   - `TestVoenValidation` — 8 test methods
   - `TestDeliveryAcceptance` — 7 test methods
   - `TestSaleOrderIntegration` — 2 test methods
   - `TestCbarRateParsing` — 2 test methods
3. For `TestCbarRateParsing`: embed a sample XML string constant in the test file (avoid network calls in tests)

**Verification:**

```bash
docker compose up -d
docker compose exec odoo odoo \
    --test-enable --stop-after-init \
    -d trade_db_test \
    -i trade_system \
    --log-level=test

# Verify in logs:
#   test_valid_voen_legal_entity ... ok
#   test_valid_voen_individual ... ok
#   test_invalid_voen_too_short ... ok
#   ...
#   test_full_state_flow ... ok
#   ...
#   Ran 19 tests ... OK

# Clean up test database:
docker compose exec db psql -U odoo -c "DROP DATABASE IF EXISTS trade_db_test;"
docker compose down
```

**Git:**

```bash
git add -A
git commit -m "M7: Automated TransactionCase tests (19 test methods)"
git push origin main
```

---

### Milestone 8 — Documentation & Final Polish

**Goal:** Complete README, add screenshots, final cleanup.

**Tasks:**

1. Update `README.md` with:
   - Project description and motivation
   - Feature list with screenshots (save PNGs in `docs/screenshots/`)
   - Prerequisites (Docker, Git)
   - Quick Start guide:
     ```bash
     git clone https://github.com/<user>/odoo-trade-az.git
     cd odoo-trade-az
     git clone --depth 1 --branch 18.0 https://github.com/odoo/odoo.git odoo
     docker compose up -d
     # Install module via browser or:
     docker compose exec odoo odoo -d trade_db -i trade_system --stop-after-init
     docker compose restart odoo
     ```
   - Migration script usage
   - Running tests
   - Architecture overview (link to PLAN.md)
   - License (LGPL-3.0)
   - Author info + link to Odify
2. Create `docs/screenshots/` with captured screenshots:
   - `acceptance_act_form.png` — form view
   - `acceptance_act_pdf.png` — printed PDF
   - `voen_validation.png` — validation error
   - `cbar_rates.png` — currency rates list
   - `migration_output.png` — terminal output
3. Add `LICENSE` file (LGPL-3.0 text)
4. Final review:
   - Remove any `print()` statements → use `_logger`
   - Ensure all XML files have `<?xml version="1.0" encoding="utf-8"?>` headers
   - Ensure all Python files have `# -*- coding: utf-8 -*-` headers
   - Verify `__manifest__.py` file order matches load dependencies

**Verification:**

```bash
# Full clean test from scratch:
docker compose down -v         # Remove volumes
docker compose up -d
docker compose exec odoo odoo -d trade_db -i trade_system --stop-after-init
docker compose restart odoo
# Verify all features work in browser
# Run migration script
# Run tests
docker compose down
```

**Git:**

```bash
git add -A
git commit -m "M8: Complete README, screenshots, and final polish"
git push origin main
```

---

## Appendix A — `__manifest__.py` Final State

```python
# -*- coding: utf-8 -*-
{
    'name': 'TradeSystem',
    'version': '18.0.1.0.0',
    'category': 'Sales',
    'summary': 'Trade management with delivery acceptance tracking for Azerbaijan',
    'description': """
TradeSystem — Odoo 18 Custom Module for Azerbaijani Trade Operations
=====================================================================
* Delivery Acceptance Act (Qəbul-Təhvil Aktı) with full state machine
* VÖEN (Tax ID) validation on partners
* QWeb PDF report for formal acceptance documents
* AZN exchange rate sync from Central Bank of Azerbaijan (cbar.az)
* Legacy data migration from CSV via XML-RPC
    """,
    'author': '<Your Name>',
    'website': 'https://github.com/<user>/odoo-trade-az',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'sale_management',
        'stock',
        'contacts',
    ],
    'data': [
        # Security (must load first)
        'security/trade_system_groups.xml',
        'security/ir.model.access.csv',
        # Data
        'data/sequence_data.xml',
        'data/cron_data.xml',
        # Views
        'views/res_partner_views.xml',
        'views/delivery_acceptance_views.xml',
        'views/sale_order_views.xml',
        'views/stock_picking_views.xml',
        'views/menu_views.xml',
        # Reports
        'reports/acceptance_act_report.xml',
        'reports/acceptance_act_template.xml',
    ],
    'demo': [],
    'installable': True,
    'application': True,
    'auto_install': False,
}
```

---

## Appendix B — Dependency Graph

```mermaid
flowchart TD
    M0["M0: Repo & Docker"] --> M1["M1: Scaffold & VÖEN"]
    M1 --> M2["M2: Acceptance Model"]
    M2 --> M3["M3: SO & Picking Integration"]
    M2 --> M4["M4: QWeb PDF Report"]
    M1 --> M5["M5: CBAR Rate Sync"]
    M1 --> M6["M6: Migration Script"]
    M3 --> M7["M7: Automated Tests"]
    M4 --> M7
    M5 --> M7
    M7 --> M8["M8: Docs & Polish"]

    style M0 fill:#e3f2fd
    style M1 fill:#e3f2fd
    style M2 fill:#fff3e0
    style M3 fill:#fff3e0
    style M4 fill:#e8f5e9
    style M5 fill:#fce4ec
    style M6 fill:#f3e5f5
    style M7 fill:#fffde7
    style M8 fill:#e0f7fa
```

> [!TIP]
> Milestones 4, 5, and 6 can be worked on in parallel after M2 is complete.

---

## Appendix C — Key Technical References

| Resource | URL |
|---|---|
| Odoo 18 ORM Documentation | https://www.odoo.com/documentation/18.0/developer/reference/backend/orm.html |
| Odoo 18 QWeb Reports | https://www.odoo.com/documentation/18.0/developer/reference/backend/reports.html |
| Odoo 18 Module Structure | https://www.odoo.com/documentation/18.0/developer/tutorials/server_framework_101.html |
| CBAR Daily XML Feed | `https://cbar.az/currencies/DD.MM.YYYY.xml` |
| Odoo XML-RPC External API | https://www.odoo.com/documentation/18.0/developer/reference/external_api.html |
| Odoo Testing Guide | https://www.odoo.com/documentation/18.0/developer/reference/backend/testing.html |
| Python `stdnum` VÖEN | https://github.com/arthurdejong/python-stdnum |
