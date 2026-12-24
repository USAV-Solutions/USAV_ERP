import type { UserRole } from '../types/auth'

export interface ModuleNavItem {
  title: string
  path: string
  section: string
  moduleKey: string
  permission: string
  roles: UserRole[]
  keywords?: string
  iconKey:
    | 'dashboard'
    | 'calendar'
    | 'mail'
    | 'orbit'
    | 'warehouse'
    | 'scan'
    | 'photo'
    | 'ai'
    | 'eod'
    | 'inventory'
    | 'listings'
    | 'create_listing'
    | 'orders'
    | 'returns'
    | 'purchasing'
    | 'reports'
    | 'bank'
    | 'users'
    | 'org'
}

const nav = (
  section: string,
  moduleKey: string,
  permission: string,
  iconKey: ModuleNavItem['iconKey'],
  title: string,
  path: string,
  roles: UserRole[],
  keywords?: string,
): ModuleNavItem => ({ section, moduleKey, permission, iconKey, title, path, roles, keywords })

export const MODULE_NAV_REGISTRY: ModuleNavItem[] = [
  nav('Workspace', 'dashboard', 'dashboard.view', 'dashboard', 'Dashboard', '/', ['ADMIN', 'WAREHOUSE_OP', 'SALES_REP', 'ACCOUNTANT'], 'home overview metrics kpi'),
  nav('Workspace', 'task_calendar', 'task_calendar.view', 'calendar', 'Task Calendar', '/tasks', ['ADMIN', 'WAREHOUSE_OP', 'PACKER', 'SALES_REP', 'ACCOUNTANT'], 'tasks calendar schedule automation reminders'),
  nav('Workspace', 'task_calendar', 'task_calendar.view', 'mail', 'Email', '/mail', ['ADMIN', 'WAREHOUSE_OP', 'PACKER', 'SALES_REP', 'ACCOUNTANT'], 'email mail inbox gmail zoho imap focus signal noise'),
  nav('Workspace', 'orbit', 'orbit.view', 'orbit', 'Orbit', '/catalog/listings/graph', ['ADMIN', 'SALES_REP', 'WAREHOUSE_OP'], 'graph listings visual map'),
  nav('Warehouse', 'warehouse', 'warehouse.view', 'warehouse', 'Warehouse Ops', '/warehouse/ops', ['ADMIN', 'WAREHOUSE_OP', 'PACKER'], 'operations stock lookup bins'),
  nav('Warehouse', 'warehouse', 'warehouse.scan', 'scan', 'Scan Barcodes', '/scan', ['ADMIN', 'WAREHOUSE_OP', 'PACKER'], 'scanner barcode warehouse'),
  nav('Warehouse', 'warehouse', 'warehouse.scan', 'photo', 'Photo Station', '/scan/photo-station', ['ADMIN', 'WAREHOUSE_OP', 'PACKER'], 'camera photos intake'),
  nav('Warehouse', 'warehouse', 'warehouse.scan', 'ai', 'AI Diagnostics', '/scan/photo-station/test-diagnostics', ['ADMIN', 'WAREHOUSE_OP', 'PACKER'], 'sandbox ocr ai test'),
  nav('Warehouse', 'warehouse', 'warehouse.eod', 'eod', 'End-of-Day Verify', '/scan/end-of-day', ['ADMIN', 'WAREHOUSE_OP', 'PACKER'], 'eod verification shipping'),
  nav('Catalog', 'inventory', 'inventory.view', 'inventory', 'Inventory', '/catalog/inventory', ['ADMIN', 'SALES_REP'], 'sku products variants stock'),
  nav('Catalog', 'listings', 'listings.view', 'listings', 'Active Listings', '/catalog/listings/active', ['ADMIN', 'SALES_REP'], 'ebay amazon marketplace'),
  nav('Catalog', 'listings', 'listings.create', 'create_listing', 'Create Listing', '/catalog/listings/create', ['ADMIN', 'SALES_REP'], 'new ebay listing draft'),
  nav('Operations', 'orders', 'orders.view', 'orders', 'Orders', '/orders', ['ADMIN', 'SALES_REP', 'WAREHOUSE_OP', 'PACKER'], 'sales shipments fulfillment zoho'),
  nav('Operations', 'returns', 'returns.view', 'returns', 'Returns', '/returns', ['ADMIN', 'SALES_REP', 'WAREHOUSE_OP'], 'rma refunds'),
  nav('Operations', 'purchasing', 'purchasing.view', 'purchasing', 'Purchasing', '/purchasing', ['ADMIN', 'SALES_REP', 'WAREHOUSE_OP'], 'po vendors receiving'),
  nav('Finance', 'accounting', 'accounting.view', 'reports', 'Reports', '/accounting/reports', ['ADMIN', 'ACCOUNTANT'], 'accounting financial ledger'),
  nav('Finance', 'accounting', 'accounting.convert', 'bank', 'Bank Conversion', '/accounting/bank-convert', ['ADMIN', 'ACCOUNTANT'], 'pdf statement csv chase boa'),
  nav('Admin', 'admin', 'org.admin', 'org', 'Organization Studio', '/admin/organization', ['ADMIN'], 'departments roles permissions modules rbac setup'),
  nav('Admin', 'admin', 'users.manage_org', 'users', 'Users', '/admin/users', ['ADMIN'], 'roles permissions accounts'),
]

export const SECTION_ORDER = ['Workspace', 'Warehouse', 'Catalog', 'Operations', 'Finance', 'Admin'] as const
