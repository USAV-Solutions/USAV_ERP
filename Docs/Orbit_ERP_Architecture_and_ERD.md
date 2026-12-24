# Orbit — Agentic AI ERP Architecture & Entity Diagram

> **Purpose:** Blueprint for evolving `USAV_ERP` into **Orbit**, a modular, flexible, mobile-friendly Agentic AI ERP built on **Python / FastAPI + PostgreSQL + React / TypeScript (PWA)**.

---

## 1. Core vs. Sub-Module Hierarchy

Orbit organizes every operational capability under **6 Core Modules** plus **1 Administrator Control Plane**:

| Core Module | Sub-Modules | Existing `USAV_ERP` Assets Reused | Stage 1 & Future Capabilities |
|---|---|---|---|
| **1. Dashboard** | *(Aggregates all modules)* | `dashboard` KPIs, `Dashboard.tsx` | Role-customizable widget grid, browser-like multi-tab view switcher, cross-module live event pulse |
| **2. Task Calendar** | **Email** *(Stage 3)* | *(New core module)* | Unified schedule, SLA reminders, **AI-assigned scheduled automation rules**, email-to-task triage |
| **3. Inventory** | **Listing**, **Stock** | `product_family`, `product_identity`, `product_variant`, `bundle_component`, `platform_listing`, `inventory_item`, `catalog_dedup` | Immutable `stock_movement` ledger, warehouse bins, listing templates, AI dedup & SKU normalization |
| **4. Sales** | **Channel / Platforms** | `orders`, `order_item`, `physical_scans`, `fba`, `tracking`, `sync`, `ebay`/`ecwid`/`walmart`/`amazon`/`shopify` | Dynamic DB-driven `channel_account` registry, unified packing & EOD verification |
| **5. Marketing** | **Multimedia**, **Customer**, **After Sales** | `customer`, `returns` (`return_record`, `return_item`), Photo Station, NAS media paths | Unified DAM (`media_asset`), CRM 360° `Customer` profile, RMA/dispute cases |
| **6. Purchasing** | **Receiving** | `vendor`, `purchase_order`, `purchase_order_item` | Dedicated dock **Receiving** (`receiving_batch` / `receiving_item`) with mobile barcode scan & QA grading |
| **7. Administrator** *(Control Plane)* | **Org & RBAC**, **API & Connectors**, **Automations & AI Agents**, *(optional: Finance/Accounting)* | `organization.py`, `users`, `accounting` | Dynamic departments/roles/permissions, plug-and-play **Connector Hub** (Sheet/CSV ↔ Live API), scheduled **Automation Rules**, agent audit logs |

---

## 2. End-to-End Dataflow Architecture

```mermaid
flowchart TB
    subgraph UI["Orbit Shell (Browser-Like Multi-Tab Desktop + Mobile PWA)"]
        Dash["1. Dashboard Core\n(Customizable Widgets, Tab Switcher, Cross-Module Summary)"]
        Mob["Mobile Field Mode\n(Bottom Nav, Camera Scan, Quick Tasks)"]
    end

    subgraph ADMIN["7. Administrator Control Plane"]
        OrgRBAC["Org, Departments, Roles & ModuleConfig"]
        APIHub["API & Connector Hub\n(MANUAL / SHEET_IMPORT <-> API_PULL / WEBHOOK)"]
        AutoEng["Scheduled Automation Engine\n(AI Rule Drafter + Non-API <-> API Auto-Upgrade)"]
    end

    subgraph INGEST["Universal External Layer"]
        Sheets["Manual & Sheet/CSV Bridge\n(CSV Upload, Watch Folder, Google Sheets)"]
        LiveAPIs["Live API Connectors\n(Zoho, eBay, Ecwid, Walmart, Future: Amazon SP-API, ShipStation, Gmail)"]
    end

    subgraph CORE["6 Core Modules & Sub-Modules"]
        direction LR

        subgraph M_TASK["2. Task Calendar"]
            TaskCal["Task Calendar Core"]
            EmailSub["Sub: Email"]
            EmailSub -->|"Creates / Links Tasks"| TaskCal
        end

        subgraph M_PURCH["6. Purchasing"]
            Purch["Purchasing Core\n(Vendors, POs)"]
            Recv["Sub: Receiving"]
            Purch -->|"Expected Inbound"| Recv
        end

        subgraph M_INV["3. Inventory"]
            Inv["Inventory Core\n(UPIS-H & Dedup)"]
            Stock["Sub: Stock"]
            Listing["Sub: Listing"]
            Stock --- Inv
            Listing --- Inv
        end

        subgraph M_SALES["4. Sales"]
            Sales["Sales Core\n(Orders & Fulfillment)"]
            Channel["Sub: Channel / Platforms"]
            Channel --- Sales
        end

        subgraph M_MKT["5. Marketing"]
            Mkt["Marketing Core"]
            Media["Sub: Multimedia"]
            Cust["Sub: Customer"]
            After["Sub: After Sales"]
            Mkt --> Media
            Mkt --> Cust
            Mkt --> After
        end
    end

    Bus["Domain Events & ImportJob Ledger"]

    Recv -->|"Stock In"| Stock
    Listing -->|"Publish Listings"| Channel
    Channel -->|"Orders"| Sales
    Sales -->|"Reserve / Deduct"| Stock
    Sales -->|"Buyer Profile"| Cust
    Sales -->|"Packing Proof"| Media
    Media -->|"Product Assets"| Listing
    Sales -->|"Returns"| After
    After -->|"Restock / RMA"| Stock

    Sheets --> APIHub
    LiveAPIs --> APIHub
    APIHub <-->|"Auto-Routed Sync"| Channel
    APIHub <-->|"PO / Bill Sync"| Purch
    APIHub <-->|"Email Sync"| EmailSub

    AutoEng -->|"Non-API: Import Sheet / Watch Folder / Task Reminder"| TaskCal
    AutoEng -->|"Non-API: Staged CSV Import"| Bus
    AutoEng -->|"API-AUTO: Scheduled Connector Sync"| APIHub

    M_TASK & M_PURCH & M_INV & M_SALES & M_MKT --> Bus
    Bus -->|"Live KPIs & Event Pulse"| Dash
    OrgRBAC -.->|"Governs Access & Widgets"| UI
    Dash <--> Mob
```

---

## 3. Non-API → Live API Auto-Upgrade Workflow

Instead of hardcoding `"import ShipStation CSV"` or `"call Amazon SP-API"` inside module code, Orbit binds scheduled `AutomationRule` records to an `IntegrationConnector`:

| Stage | Connector Mode | What the Scheduled Rule Executes at Time-of-Day |
|---|---|---|
| **Today (No API Key)** | `MANUAL` or `SHEET_IMPORT` | Runs `non_api_action_type`: reads a watch folder (`IMPORT_WATCH_FOLDER`), checks a configured sheet URL (`IMPORT_SHEET`), or creates a `TaskItem` reminder on **Task Calendar** (`CREATE_CALENDAR_TASK`). If a file is missing, it logs `NEEDS_MANUAL_ACTION` and posts a high-priority task with a direct link to the Connector Hub. |
| **Future (API Connected)** | `API_PULL` or `WEBHOOK` | When `auto_upgrade_on_api = true`, the exact same scheduled rule automatically switches to `API_AUTO` (`CONNECTOR_SYNC`), creates an `ImportJob(source_type="API_PULL")`, updates `connector.last_sync_at`, and emits a `DomainEvent`. |

---

## 4. Database Entity Relationship Diagram (Stage 1 Core + Existing ERP)

```mermaid
erDiagram
    organizations ||--o{ departments : owns
    organizations ||--o{ roles : defines
    organizations ||--o{ module_configs : configures
    organizations ||--o{ integration_connectors : connects
    organizations ||--o{ automation_rules : schedules
    organizations ||--o{ domain_events : emits
    organizations ||--o{ task_items : tracks
    organizations ||--o{ import_jobs : logs

    roles ||--o{ role_permissions : has
    permissions ||--o{ role_permissions : grants
    departments ||--o{ users : assigns
    roles ||--o{ users : grants

    users ||--o{ dashboard_layouts : personalizes
    roles ||--o{ dashboard_layouts : defaults
    users ||--o{ workspace_tab_sessions : saves
    users ||--o{ task_items : assigned_to
    users ||--o{ import_jobs : uploads

    integration_connectors ||--o{ automation_rules : powers
    integration_connectors ||--o{ import_jobs : executes
    automation_rules ||--o{ import_jobs : triggers
    automation_rules ||--o{ task_items : spawns

    product_family ||--o{ product_identity : owns
    product_identity ||--o{ product_variant : variants
    product_variant ||--o{ platform_listing : listed_as
    product_variant ||--o{ inventory_item : stocked_as

    customer ||--o{ orders : places
    orders ||--o{ order_item : contains
    platform_listing ||--o{ order_item : matched_by
    product_variant ||--o{ order_item : resolves_to
    inventory_item ||--o{ order_item : allocates
    orders ||--o{ return_record : has_returns

    vendor ||--o{ purchase_order : supplies
    purchase_order ||--o{ purchase_order_item : contains
    product_variant ||--o{ purchase_order_item : references
```

### Stage 1 New Tables (Migration `0046`)
- `dashboard_layouts` — Personal and role-default dashboard widget ordering/width layouts.
- `workspace_tab_sessions` — Persisted browser-like open tabs per user.
- `domain_events` — Cross-module event feed powering Dashboard summaries and alerts.
- `integration_connectors` — Dynamic connector registry (`MANUAL | SHEET_IMPORT | API_PULL | WEBHOOK`).
- `automation_rules` — Time-of-day scheduled rules with AI prompt metadata and Non-API → API auto-upgrade.
- `import_jobs` — Unified CSV/Sheet/Watch-Folder/API import audit ledger.
- `task_items` — Core Task Calendar items linked to modules, automation rules, and deep-links.

---

## 5. Phased Rollout Roadmap
1. **Stage 1 (Current):** Foundation tables (`0046`), `orbit_workspace` API & scheduler, AI rule drafter, browser-like multi-tab shell, mobile PWA bottom nav, customizable Dashboard, Task Calendar, and Admin Connector Hub + Automations tabs.
2. **Stage 2:** Nested core/sub-module reorganization, `warehouse_bin` + `stock_movement` ledger (`Inventory → Stock`), and `receiving_batch`/`receiving_item` (`Purchasing → Receiving`).
3. **Stage 3:** `email_thread`/`email_message` (`Task Calendar → Email`), `media_asset`/`media_link` (`Marketing → Multimedia`), and `after_sales_case` (`Marketing → After Sales`).
4. **Stage 4:** Full `Ctrl+K` agentic tool execution across all 6 core modules with human-in-the-loop approval cards and `agent_action_log`.
