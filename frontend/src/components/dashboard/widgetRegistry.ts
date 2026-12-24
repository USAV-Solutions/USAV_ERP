export interface DashboardWidgetMeta {
  id: string
  title: string
  description: string
  defaultColSpan: number
  allowHalfWidth: boolean
}

export const DASHBOARD_WIDGET_META: Record<string, DashboardWidgetMeta> = {
  orbit_quick_modules: {
    id: 'orbit_quick_modules',
    title: 'Orbit Core Modules',
    description: 'Quick-launch summary cards for Task Calendar, Inventory, Sales, Purchasing, and Admin.',
    defaultColSpan: 12,
    allowHalfWidth: false,
  },
  task_calendar_today: {
    id: 'task_calendar_today',
    title: 'Task Calendar Today',
    description: 'Due tasks and scheduled import reminders with one-click completion.',
    defaultColSpan: 6,
    allowHalfWidth: true,
  },
  automation_pulse: {
    id: 'automation_pulse',
    title: 'Automation & Event Pulse',
    description: 'Live cross-module events and Non-API vs API-AUTO scheduled rule status.',
    defaultColSpan: 6,
    allowHalfWidth: true,
  },
  delayed_po_alerts: {
    id: 'delayed_po_alerts',
    title: 'Delayed PO Alerts',
    description: 'Purchase orders unreceived for more than 6 days.',
    defaultColSpan: 12,
    allowHalfWidth: true,
  },
  best_selling_analytics: {
    id: 'best_selling_analytics',
    title: 'Best-Selling Analytics',
    description: 'Sales KPIs, trend chart, platform breakdown, and top-performing SKUs.',
    defaultColSpan: 12,
    allowHalfWidth: false,
  },
}
