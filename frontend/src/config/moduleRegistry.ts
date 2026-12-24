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

export const MODULE_NAV_REGISTRY: ModuleNavItem[] = [
  {
    title: 'Dashboard',
    path: '/',
    section: 'Workspace',
    moduleKey: 'dashboard',
    permission: 'dashboard.view',
    roles: ['ADMIN', 'WAREHOUSE_OP', 'SALES_REP', 'ACCOUNTANT'],
    keywords: 'home overview metrics kpi',
    iconKey: 'dashboard',
  },
  {
    title: 'Orbit',
    path: '/catalog/listings/graph',
    section: 'Workspace',
    moduleKey: 'orbit',
    permission: 'orbit.view',
    roles: ['ADMIN', 'SALES_REP', 'WAREHOUSE_OP'],
    keywords: 'graph listings visual map',
    iconKey: 'orbit',
  },
  {
    title: 'Warehouse Ops',
    path: '/warehouse/ops',
    section: 'Warehouse',
    moduleKey: 'warehouse',
    permission: 'warehouse.view',
    roles: ['ADMIN', 'WAREHOUSE_OP', 'PACKER'],
    keywords: 'operations stock lookup bins',
    iconKey: 'warehouse',
  },
  {
    title: 'Scan Barcodes',
    path: '/scan',
    section: 'Warehouse',
    moduleKey: 'warehouse',
    permission: 'warehouse.scan',
    roles: ['ADMIN', 'WAREHOUSE_OP', 'PACKER'],
    keywords: 'scanner barcode warehouse',
    iconKey: 'scan',
  },
  {
    title: 'Photo Station',
    path: '/scan/photo-station',
    section: 'Warehouse',
    moduleKey: 'warehouse',
    permission: 'warehouse.scan',
    roles: ['ADMIN', 'WAREHOUSE_OP', 'PACKER'],
    keywords: 'camera photos intake',
    iconKey: 'photo',
  },
  {
    title: 'AI Diagnostics',
    path: '/scan/photo-station/test-diagnostics',
    section: 'Warehouse',
    moduleKey: 'warehouse',
    permission: 'warehouse.scan',
    roles: ['ADMIN', 'WAREHOUSE_OP', 'PACKER'],
    keywords: 'sandbox ocr ai test',
    iconKey: 'ai',
  },
  {
    title: 'End-of-Day Verify',
    path: '/scan/end-of-day',
    section: 'Warehouse',
    moduleKey: 'warehouse',
    permission: 'warehouse.eod',
    roles: ['ADMIN', 'WAREHOUSE_OP', 'PACKER'],
    keywords: 'eod verification shipping',
    iconKey: 'eod',
  },
  {
    title: 'Inventory',
    path: '/catalog/inventory',
    section: 'Catalog',
    moduleKey: 'inventory',
    permission: 'inventory.view',
    roles: ['ADMIN', 'SALES_REP'],
    keywords: 'sku products variants stock',
    iconKey: 'inventory',
  },
  {
    title: 'Active Listings',
    path: '/catalog/listings/active',
    section: 'Catalog',
    moduleKey: 'listings',
    permission: 'listings.view',
    roles: ['ADMIN', 'SALES_REP'],
    keywords: 'ebay amazon marketplace',
    iconKey: 'listings',
  },
  {
    title: 'Create Listing',
    path: '/catalog/listings/create',
    section: 'Catalog',
    moduleKey: 'listings',
    permission: 'listings.create',
    roles: ['ADMIN', 'SALES_REP'],
    keywords: 'new ebay listing draft',
    iconKey: 'create_listing',
  },
  {
    title: 'Orders',
    path: '/orders',
    section: 'Operations',
    moduleKey: 'orders',
    permission: 'orders.view',
    roles: ['ADMIN', 'SALES_REP', 'WAREHOUSE_OP', 'PACKER'],
    keywords: 'sales shipments fulfillment zoho',
    iconKey: 'orders',
  },
  {
    title: 'Returns',
    path: '/returns',
    section: 'Operations',
    moduleKey: 'returns',
    permission: 'returns.view',
    roles: ['ADMIN', 'SALES_REP', 'WAREHOUSE_OP'],
    keywords: 'rma refunds',
    iconKey: 'returns',
  },
  {
    title: 'Purchasing',
    path: '/purchasing',
    section: 'Operations',
    moduleKey: 'purchasing',
    permission: 'purchasing.view',
    roles: ['ADMIN', 'SALES_REP', 'WAREHOUSE_OP'],
    keywords: 'po vendors receiving',
    iconKey: 'purchasing',
  },
  {
    title: 'Reports',
    path: '/accounting/reports',
    section: 'Finance',
    moduleKey: 'accounting',
    permission: 'accounting.view',
    roles: ['ADMIN', 'ACCOUNTANT'],
    keywords: 'accounting financial ledger',
    iconKey: 'reports',
  },
  {
    title: 'Bank Conversion',
    path: '/accounting/bank-convert',
    section: 'Finance',
    moduleKey: 'accounting',
    permission: 'accounting.convert',
    roles: ['ADMIN', 'ACCOUNTANT'],
    keywords: 'pdf statement csv chase boa',
    iconKey: 'bank',
  },
  {
    title: 'Organization Studio',
    path: '/admin/organization',
    section: 'Admin',
    moduleKey: 'admin',
    permission: 'org.admin',
    roles: ['ADMIN'],
    keywords: 'departments roles permissions modules rbac setup',
    iconKey: 'org',
  },
  {
    title: 'Users',
    path: '/admin/users',
    section: 'Admin',
    moduleKey: 'admin',
    permission: 'users.manage_org',
    roles: ['ADMIN'],
    keywords: 'roles permissions accounts',
    iconKey: 'users',
  },
]

export const SECTION_ORDER = ['Workspace', 'Warehouse', 'Catalog', 'Operations', 'Finance', 'Admin'] as const
