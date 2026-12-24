import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Checkbox,
  Chip,
  Drawer,
  FormControl,
  FormControlLabel,
  Grid,
  IconButton,
  InputLabel,
  LinearProgress,
  MenuItem,
  Paper,
  Popover,
  Select,
  Stack,
  Switch,
  Divider,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TablePagination,
  TableRow,
  TextField,
  Tooltip,
  Typography,
  alpha,
  useTheme,
} from '@mui/material'
import {
  ArrowDown,
  ArrowUp,
  Boxes,
  CalendarClock,
  Check,
  ChevronDown,
  Clock,
  DollarSign,
  ExternalLink,
  PackageOpen,
  Percent,
  Plug,
  RotateCcw,
  Search,
  Settings2,
  ShoppingBag,
  Sparkles,
  Trash2,
  TrendingUp,
  Truck,
} from 'lucide-react'
import {
  BestSellingProductRow,
  BestSellingSortBy,
  fetchBestSellingPlatformBreakdown,
  fetchBestSellingProductDetail,
  fetchBestSellingProducts,
  fetchBestSellingSummary,
  fetchBestSellingTrends,
} from '../api/bestSellingDashboard'
import { listPurchaseOrdersPaged } from '../api/purchasing'
import {
  DashboardWidgetItem,
  deleteDashboardLayout,
  fetchDashboardLayout,
  fetchOrbitSummary,
  generateAiDashboardLayout,
  listTasks,
  resetDashboardLayout,
  saveDashboardLayout,
  selectDashboardLayout,
  updateTask,
} from '../api/orbit'
import { useOrbitTabs } from '../context/OrbitTabsContext'
import { DASHBOARD_WIDGET_META } from '../components/dashboard/widgetRegistry'
import { MONO_FONT_FAMILY } from '../theme'
import InspectorDrawer from '../components/common/InspectorDrawer'

const platforms = [
  'AMAZON',
  'AMAZON_RENEW',
  'AMAZON_FBA',
  'EBAY_MEKONG',
  'EBAY_USAV',
  'EBAY_DRAGON',
  'ECWID',
  'SHOPIFY',
  'WALMART',
  'WALK_IN',
  'ZOHO',
  'MANUAL',
]

const sortOptions: { value: BestSellingSortBy; label: string }[] = [
  { value: 'qty_sold', label: 'Qty Sold' },
  { value: 'revenue', label: 'Revenue' },
  { value: 'gross_profit', label: 'Gross Profit' },
  { value: 'return_rate', label: 'Return Rate' },
  { value: 'inventory_left', label: 'Inventory Left' },
  { value: 'margin', label: 'Margin' },
]

function dateDaysAgo(days: number): string {
  const value = new Date()
  value.setDate(value.getDate() - days)
  return value.toISOString().slice(0, 10)
}

function formatMoney(value: number): string {
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(value)
}

function formatPercent(value: number): string {
  return `${value.toFixed(1)}%`
}

function KpiCard({
  title,
  value,
  subvalue,
  icon,
  tone = 'primary',
}: {
  title: string
  value: string
  subvalue?: string
  icon: React.ReactNode
  tone?: 'primary' | 'success' | 'warning' | 'error'
}) {
  const theme = useTheme()
  const paletteColor = theme.palette[tone].main
  return (
    <Card sx={{ height: '100%' }}>
      <CardContent sx={{ p: 2, '&:last-child': { pb: 2 } }}>
        <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1 }}>
          <Typography variant="caption" color="text.secondary" fontWeight={600}>
            {title}
          </Typography>
          <Box
            sx={{
              width: 28,
              height: 28,
              borderRadius: '7px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              bgcolor: alpha(paletteColor, 0.12),
              color: paletteColor,
            }}
          >
            {icon}
          </Box>
        </Stack>
        <Typography variant="h6" sx={{ fontWeight: 700, fontVariantNumeric: 'tabular-nums' }}>
          {value}
        </Typography>
        {subvalue && (
          <Typography variant="caption" color="text.secondary">
            {subvalue}
          </Typography>
        )}
      </CardContent>
    </Card>
  )
}

function TopProductsChart({ rows }: { rows: BestSellingProductRow[] }) {
  const theme = useTheme()
  const top = rows.slice(0, 8)
  const maxQty = Math.max(1, ...top.map((r) => r.qty_sold))
  return (
    <Paper sx={{ p: 2.25, height: '100%', borderRadius: '10px' }}>
      <Typography variant="subtitle2" sx={{ fontSize: '0.9rem', mb: 1.75 }}>
        Top Products by Units Sold
      </Typography>
      <Stack spacing={1.15}>
        {top.map((row) => (
          <Box key={row.sku} sx={{ display: 'grid', gridTemplateColumns: '130px 1fr 48px', gap: 1.25, alignItems: 'center' }}>
            <Typography variant="caption" noWrap sx={{ fontFamily: MONO_FONT_FAMILY, fontWeight: 600 }}>
              {row.sku}
            </Typography>
            <Box sx={{ bgcolor: theme.palette.action.hover, height: 8, borderRadius: 999, overflow: 'hidden' }}>
              <Box
                sx={{
                  width: `${(row.qty_sold / maxQty) * 100}%`,
                  height: '100%',
                  borderRadius: 999,
                  bgcolor: 'primary.main',
                }}
              />
            </Box>
            <Typography variant="caption" align="right" sx={{ fontVariantNumeric: 'tabular-nums', fontWeight: 600 }}>
              {row.qty_sold}
            </Typography>
          </Box>
        ))}
        {top.length === 0 && (
          <Typography variant="body2" color="text.secondary">
            No products in selected range
          </Typography>
        )}
      </Stack>
    </Paper>
  )
}

const DEFAULT_FALLBACK_WIDGETS: DashboardWidgetItem[] = [
  { widget_id: 'orbit_quick_modules', visible: true, col_span: 12, order: 0, config: {} },
  { widget_id: 'task_calendar_today', visible: true, col_span: 6, order: 1, config: {} },
  { widget_id: 'automation_pulse', visible: true, col_span: 6, order: 2, config: {} },
  { widget_id: 'delayed_po_alerts', visible: true, col_span: 12, order: 3, config: {} },
  { widget_id: 'best_selling_analytics', visible: true, col_span: 12, order: 4, config: {} },
]

export default function Dashboard() {
  const theme = useTheme()
  const queryClient = useQueryClient()
  const { openTab } = useOrbitTabs()

  // Customizable Dashboard state
  const [editOpen, setEditOpen] = useState(false)
  const [layoutAnchor, setLayoutAnchor] = useState<HTMLElement | null>(null)
  const [aiPrompt, setAiPrompt] = useState('')
  const [layoutNameInput, setLayoutNameInput] = useState('')
  const [saveAsNewLayout, setSaveAsNewLayout] = useState(false)
  const [draftWidgets, setDraftWidgets] = useState<DashboardWidgetItem[]>(DEFAULT_FALLBACK_WIDGETS)
  const [saveAsRoleDefault, setSaveAsRoleDefault] = useState(false)

  // Best-Selling filter state
  const [startDate, setStartDate] = useState(dateDaysAgo(30))
  const [endDate, setEndDate] = useState(new Date().toISOString().slice(0, 10))
  const [platform, setPlatform] = useState('')
  const [search, setSearch] = useState('')
  const [appliedSearch, setAppliedSearch] = useState('')
  const [sortBy, setSortBy] = useState<BestSellingSortBy>('qty_sold')
  const [page, setPage] = useState(0)
  const [rowsPerPage, setRowsPerPage] = useState(25)
  const [selectedSku, setSelectedSku] = useState<string | null>(null)

  const layoutQuery = useQuery({ queryKey: ['orbit-dashboard-layout'], queryFn: fetchDashboardLayout })
  const orbitSummaryQuery = useQuery({ queryKey: ['orbit-summary'], queryFn: fetchOrbitSummary })
  const tasksQuery = useQuery({ queryKey: ['orbit-tasks', 'TODO'], queryFn: () => listTasks('TODO') })

  useEffect(() => {
    if (layoutQuery.data?.widgets?.length) {
      setDraftWidgets(layoutQuery.data.widgets)
      setLayoutNameInput(layoutQuery.data.name || 'Custom Layout')
    }
  }, [layoutQuery.data])

  const saveLayoutMutation = useMutation({
    mutationFn: saveDashboardLayout,
    onSuccess: (res) => {
      queryClient.setQueryData(['orbit-dashboard-layout'], res)
      setEditOpen(false)
      setSaveAsNewLayout(false)
    },
  })

  const selectLayoutMutation = useMutation({
    mutationFn: selectDashboardLayout,
    onSuccess: (res) => {
      queryClient.setQueryData(['orbit-dashboard-layout'], res)
      setLayoutAnchor(null)
    },
  })

  const deleteLayoutMutation = useMutation({
    mutationFn: deleteDashboardLayout,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['orbit-dashboard-layout'] })
    },
  })

  const aiGenerateMutation = useMutation({
    mutationFn: (prompt: string) => generateAiDashboardLayout({ prompt, save_immediately: true }),
    onSuccess: (res) => {
      if (res.saved_layout) {
        queryClient.setQueryData(['orbit-dashboard-layout'], res.saved_layout)
      } else {
        queryClient.invalidateQueries({ queryKey: ['orbit-dashboard-layout'] })
      }
      setAiPrompt('')
      setLayoutAnchor(null)
    },
  })

  const resetLayoutMutation = useMutation({
    mutationFn: resetDashboardLayout,
    onSuccess: (res) => {
      queryClient.setQueryData(['orbit-dashboard-layout'], res)
      setDraftWidgets(res.widgets)
    },
  })

  const completeTaskMutation = useMutation({
    mutationFn: (taskId: number) => updateTask(taskId, { status: 'DONE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['orbit-tasks'] })
      queryClient.invalidateQueries({ queryKey: ['orbit-summary'] })
    },
  })

  const filters = useMemo(
    () => ({ startDate, endDate, platform: platform || undefined }),
    [endDate, platform, startDate]
  )
  const productsFilters = useMemo(
    () => ({
      ...filters,
      search: appliedSearch || undefined,
      sortBy,
      sortDir: 'desc' as const,
      limit: rowsPerPage,
      offset: page * rowsPerPage,
    }),
    [appliedSearch, filters, page, rowsPerPage, sortBy]
  )

  const summaryQuery = useQuery({
    queryKey: ['best-selling-summary', filters],
    queryFn: () => fetchBestSellingSummary(filters),
  })
  const productsQuery = useQuery({
    queryKey: ['best-selling-products', productsFilters],
    queryFn: () => fetchBestSellingProducts(productsFilters),
  })
  const platformQuery = useQuery({
    queryKey: ['best-selling-platforms', startDate, endDate],
    queryFn: () => fetchBestSellingPlatformBreakdown({ startDate, endDate }),
  })
  const trendsQuery = useQuery({
    queryKey: ['best-selling-trends', filters, selectedSku],
    queryFn: () => fetchBestSellingTrends({ ...filters, sku: selectedSku || undefined }),
  })
  const detailQuery = useQuery({
    queryKey: ['best-selling-product-detail', selectedSku, startDate, endDate],
    queryFn: () => fetchBestSellingProductDetail(selectedSku || '', { startDate, endDate }),
    enabled: Boolean(selectedSku),
  })
  const delayedPurchasesQuery = useQuery({
    queryKey: ['delayed-purchases-count'],
    queryFn: () =>
      listPurchaseOrdersPaged({
        deliverStatus: 'UNRECEIVED',
        orderDateTo: dateDaysAgo(6),
        limit: 100,
      }),
  })

  const rows = productsQuery.data?.rows ?? []
  const summary = summaryQuery.data
  const orbitSummary = orbitSummaryQuery.data
  const totalRows = productsQuery.data?.total ?? 0
  const loading = summaryQuery.isLoading || productsQuery.isLoading

  const activeWidgets = useMemo(() => {
    const base = layoutQuery.data?.widgets?.length ? layoutQuery.data.widgets : DEFAULT_FALLBACK_WIDGETS
    return [...base].filter((w) => w.visible).sort((a, b) => a.order - b.order)
  }, [layoutQuery.data])

  const moveWidget = (index: number, delta: number) => {
    setDraftWidgets((prev) => {
      const next = [...prev]
      const target = index + delta
      if (target < 0 || target >= next.length) return prev
      ;[next[index], next[target]] = [next[target], next[index]]
      return next.map((item, idx) => ({ ...item, order: idx }))
    })
  }

  const renderWidget = (widgetId: string) => {
    switch (widgetId) {
      case 'orbit_quick_modules': {
        const cards = [
          {
            label: 'Task Calendar',
            path: '/tasks',
            metric: `${orbitSummary?.open_tasks ?? 0} open`,
            sub: `${orbitSummary?.due_tasks_today ?? 0} due today`,
            icon: <CalendarClock size={16} />,
          },
          {
            label: 'Inventory',
            path: '/catalog/inventory',
            metric: 'Catalog & Stock',
            sub: 'UPIS-H + Orbit Graph',
            icon: <Boxes size={16} />,
          },
          {
            label: 'Sales / Orders',
            path: '/orders',
            metric: `${orbitSummary?.unmatched_orders ?? 0} unmatched`,
            sub: `${summary?.orders_included ?? 0} recent orders`,
            icon: <ShoppingBag size={16} />,
          },
          {
            label: 'Purchasing',
            path: '/purchasing',
            metric: `${orbitSummary?.delayed_pos ?? delayedPurchasesQuery.data?.length ?? 0} delayed POs`,
            sub: 'Vendors & receiving',
            icon: <Truck size={16} />,
          },
          {
            label: 'API & Automations',
            path: '/admin/organization?tab=connectors',
            metric: `${orbitSummary?.api_connectors_count ?? 0} API · ${orbitSummary?.sheet_or_manual_connectors_count ?? 0} Sheet`,
            sub: `${orbitSummary?.active_automations ?? 0} scheduled rules`,
            icon: <Plug size={16} />,
          },
        ]
        return (
          <Grid container spacing={1.5}>
            {cards.map((card) => (
              <Grid item xs={6} sm={4} md={2.4} key={card.label}>
                <Card
                  onClick={() => openTab(card.path, card.label)}
                  sx={{
                    height: '100%',
                    cursor: 'pointer',
                    transition: 'border-color 0.14s ease, transform 0.12s ease',
                    '&:hover': {
                      borderColor: theme.palette.primary.main,
                      transform: 'translateY(-1px)',
                    },
                  }}
                >
                  <CardContent sx={{ p: 1.75, '&:last-child': { pb: 1.75 } }}>
                    <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 0.75 }}>
                      <Box sx={{ color: theme.palette.primary.main, display: 'flex' }}>{card.icon}</Box>
                      <ExternalLink size={12} style={{ opacity: 0.5 }} />
                    </Stack>
                    <Typography variant="body2" fontWeight={650} noWrap>
                      {card.label}
                    </Typography>
                    <Typography variant="caption" color="text.primary" display="block" fontWeight={600}>
                      {card.metric}
                    </Typography>
                    <Typography variant="caption" color="text.secondary" noWrap display="block">
                      {card.sub}
                    </Typography>
                  </CardContent>
                </Card>
              </Grid>
            ))}
          </Grid>
        )
      }

      case 'task_calendar_today': {
        const todoTasks = (tasksQuery.data ?? []).slice(0, 5)
        return (
          <Paper sx={{ p: 2, height: '100%', borderRadius: '10px' }}>
            <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1.5 }}>
              <Stack direction="row" spacing={0.75} alignItems="center">
                <CalendarClock size={16} />
                <Typography variant="subtitle2" sx={{ fontWeight: 650 }}>
                  Task Calendar Queue
                </Typography>
              </Stack>
              <Button size="small" onClick={() => openTab('/tasks', 'Task Calendar')}>
                Open All
              </Button>
            </Stack>
            <Stack spacing={0.75}>
              {todoTasks.map((task) => (
                <Box
                  key={task.id}
                  sx={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 1,
                    p: 0.75,
                    borderRadius: '7px',
                    border: `1px solid ${theme.palette.divider}`,
                  }}
                >
                  <Checkbox
                    size="small"
                    checked={false}
                    onChange={() => completeTaskMutation.mutate(task.id)}
                  />
                  <Box sx={{ flex: 1, minWidth: 0 }}>
                    <Typography variant="body2" fontWeight={550} noWrap>
                      {task.title}
                    </Typography>
                    <Typography variant="caption" color="text.secondary">
                      {task.source_type === 'AUTOMATION_RULE' ? 'Scheduled Rule' : task.priority}
                    </Typography>
                  </Box>
                  {task.action_url && (
                    <IconButton size="small" onClick={() => openTab(task.action_url!)}>
                      <ExternalLink size={13} />
                    </IconButton>
                  )}
                </Box>
              ))}
              {todoTasks.length === 0 && (
                <Typography variant="body2" color="text.secondary" sx={{ py: 1.5 }}>
                  All caught up. Assign scheduled rules in Task Calendar to automate daily reminders or imports.
                </Typography>
              )}
            </Stack>
          </Paper>
        )
      }

      case 'automation_pulse': {
        const events = (orbitSummary?.recent_events ?? []).slice(0, 5)
        return (
          <Paper sx={{ p: 2, height: '100%', borderRadius: '10px' }}>
            <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1.5 }}>
              <Stack direction="row" spacing={0.75} alignItems="center">
                <Clock size={16} />
                <Typography variant="subtitle2" sx={{ fontWeight: 650 }}>
                  Automation & Event Pulse
                </Typography>
              </Stack>
              <Button size="small" onClick={() => openTab('/admin/organization?tab=automations', 'Organization Studio')}>
                Manage Rules
              </Button>
            </Stack>
            <Stack direction="row" spacing={0.75} sx={{ mb: 1.25 }} flexWrap="wrap" useFlexGap>
              <Chip size="small" color="success" variant="outlined" label={`${orbitSummary?.api_connectors_count ?? 0} API-AUTO`} />
              <Chip size="small" color="warning" variant="outlined" label={`${orbitSummary?.sheet_or_manual_connectors_count ?? 0} Sheet/Manual`} />
              <Chip size="small" variant="outlined" label={`${orbitSummary?.active_automations ?? 0} Active Rules`} />
            </Stack>
            <Stack spacing={0.75}>
              {events.map((ev) => (
                <Box key={ev.id} sx={{ pb: 0.75, borderBottom: `1px solid ${theme.palette.divider}`, '&:last-child': { borderBottom: 'none' } }}>
                  <Typography variant="body2" sx={{ fontSize: '0.8rem', fontWeight: 550 }}>
                    {ev.title}
                  </Typography>
                  <Typography variant="caption" color="text.secondary">
                    {ev.module_key} · {new Date(ev.occurred_at).toLocaleString()}
                  </Typography>
                </Box>
              ))}
              {events.length === 0 && (
                <Typography variant="body2" color="text.secondary">
                  No domain events recorded yet. Upload a CSV or run a scheduled rule to see live activity.
                </Typography>
              )}
            </Stack>
          </Paper>
        )
      }

      case 'delayed_po_alerts': {
        if (!delayedPurchasesQuery.data?.length) return null
        return (
          <Alert
            severity="warning"
            sx={{ borderRadius: '8px' }}
            action={
              <Button color="inherit" size="small" onClick={() => openTab('/purchasing?filter=delayed', 'Purchasing')}>
                View Orders
              </Button>
            }
          >
            There {delayedPurchasesQuery.data.length === 1 ? 'is 1 purchase order' : `are ${delayedPurchasesQuery.data.length} purchase orders`} that have been in 'UNRECEIVED' status for over 6 days.
          </Alert>
        )
      }

      case 'best_selling_analytics':
        return (
          <Box>
            {/* Compact Filter Bar */}
            <Paper sx={{ p: 1.75, mb: 2, borderRadius: '10px' }}>
              <Stack direction={{ xs: 'column', md: 'row' }} spacing={1.5} alignItems={{ xs: 'stretch', md: 'center' }}>
                <TextField
                  label="Start Date"
                  type="date"
                  size="small"
                  value={startDate}
                  onChange={(event) => {
                    setPage(0)
                    setStartDate(event.target.value)
                  }}
                  InputLabelProps={{ shrink: true }}
                />
                <TextField
                  label="End Date"
                  type="date"
                  size="small"
                  value={endDate}
                  onChange={(event) => {
                    setPage(0)
                    setEndDate(event.target.value)
                  }}
                  InputLabelProps={{ shrink: true }}
                />
                <FormControl size="small" sx={{ minWidth: 165 }}>
                  <InputLabel>Platform</InputLabel>
                  <Select
                    value={platform}
                    label="Platform"
                    onChange={(event) => {
                      setPage(0)
                      setPlatform(event.target.value)
                    }}
                  >
                    <MenuItem value="">All Platforms</MenuItem>
                    {platforms.map((item) => (
                      <MenuItem value={item} key={item}>
                        {item}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
                <TextField
                  label="SKU or Product"
                  size="small"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter') {
                      setPage(0)
                      setAppliedSearch(search)
                    }
                  }}
                  sx={{ minWidth: { md: 220 }, flex: { md: 1 } }}
                />
                <Button
                  variant="contained"
                  startIcon={<Search size={14} strokeWidth={2} />}
                  onClick={() => {
                    setPage(0)
                    setAppliedSearch(search)
                  }}
                  sx={{ height: 36, px: 2 }}
                >
                  Search
                </Button>
                <FormControl size="small" sx={{ minWidth: 145 }}>
                  <InputLabel>Sort</InputLabel>
                  <Select
                    value={sortBy}
                    label="Sort"
                    onChange={(event) => {
                      setPage(0)
                      setSortBy(event.target.value as BestSellingSortBy)
                    }}
                  >
                    {sortOptions.map((option) => (
                      <MenuItem value={option.value} key={option.value}>
                        {option.label}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
              </Stack>
            </Paper>

            {loading && <LinearProgress sx={{ mb: 2, borderRadius: 1 }} />}
            {(summaryQuery.isError || productsQuery.isError) && (
              <Alert severity="error" sx={{ mb: 2, borderRadius: '8px' }}>
                Failed to load dashboard data
              </Alert>
            )}

            <Grid container spacing={1.75} sx={{ mb: 2.5 }}>
              <Grid item xs={12} sm={6} md={2.4}>
                <KpiCard
                  title="Units Sold"
                  value={String(summary?.total_units_sold ?? 0)}
                  subvalue={`${summary?.orders_included ?? 0} orders`}
                  icon={<ShoppingBag size={15} strokeWidth={1.85} />}
                />
              </Grid>
              <Grid item xs={12} sm={6} md={2.4}>
                <KpiCard
                  title="Revenue"
                  value={formatMoney(summary?.total_revenue ?? 0)}
                  subvalue={`${summary?.sku_count ?? 0} SKUs`}
                  icon={<DollarSign size={15} strokeWidth={1.85} />}
                />
              </Grid>
              <Grid item xs={12} sm={6} md={2.4}>
                <KpiCard
                  title="Gross Profit"
                  value={formatMoney(summary?.gross_profit ?? 0)}
                  subvalue={`${formatPercent(summary?.average_margin_percent ?? 0)} margin`}
                  icon={<TrendingUp size={15} strokeWidth={1.85} />}
                  tone="success"
                />
              </Grid>
              <Grid item xs={12} sm={6} md={2.4}>
                <KpiCard
                  title="Return Rate"
                  value={formatPercent(summary?.return_rate_percent ?? 0)}
                  subvalue="Linked returns"
                  icon={<RotateCcw size={15} strokeWidth={1.85} />}
                  tone="warning"
                />
              </Grid>
              <Grid item xs={12} sm={6} md={2.4}>
                <KpiCard
                  title="Low Stock Best Sellers"
                  value={String(summary?.low_stock_best_sellers ?? 0)}
                  subvalue="Top 10 SKUs"
                  icon={<PackageOpen size={15} strokeWidth={1.85} />}
                  tone={(summary?.low_stock_best_sellers ?? 0) > 0 ? 'error' : 'primary'}
                />
              </Grid>
            </Grid>

            <Grid container spacing={2} sx={{ mb: 2.5 }}>
              <Grid item xs={12} lg={7}>
                <TopProductsChart rows={rows} />
              </Grid>
              <Grid item xs={12} lg={5}>
                <Paper sx={{ p: 2.25, height: '100%', borderRadius: '10px' }}>
                  <Typography variant="subtitle2" sx={{ fontSize: '0.9rem', mb: 1.75 }}>
                    Platform Breakdown
                  </Typography>
                  <Stack spacing={1.25}>
                    {(platformQuery.data ?? []).map((row) => (
                      <Box
                        key={row.platform}
                        sx={{
                          display: 'grid',
                          gridTemplateColumns: '1fr auto',
                          gap: 1,
                          pb: 1,
                          borderBottom: `1px solid ${theme.palette.divider}`,
                          '&:last-child': { borderBottom: 'none', pb: 0 },
                        }}
                      >
                        <Box>
                          <Typography variant="body2" fontWeight={600}>
                            {row.platform}
                          </Typography>
                          <Typography variant="caption" color="text.secondary">
                            {row.qty_sold} units · {formatPercent(row.return_rate_percent)} returns
                          </Typography>
                        </Box>
                        <Box sx={{ textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                          <Typography variant="body2" fontWeight={600}>
                            {formatMoney(row.revenue)}
                          </Typography>
                          <Typography variant="caption" color="success.main" fontWeight={550}>
                            {formatMoney(row.gross_profit)}
                          </Typography>
                        </Box>
                      </Box>
                    ))}
                  </Stack>
                </Paper>
              </Grid>
            </Grid>

            <Paper sx={{ borderRadius: '10px', overflow: 'hidden' }}>
              <Box sx={{ px: 2.25, py: 1.75, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <Typography variant="subtitle2" sx={{ fontSize: '0.92rem' }}>
                  Best-Selling SKUs
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  Click a row to inspect SKU details
                </Typography>
              </Box>
              <TableContainer>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>SKU</TableCell>
                      <TableCell>Product</TableCell>
                      <TableCell align="right">Units</TableCell>
                      <TableCell align="right">Revenue</TableCell>
                      <TableCell align="right">Gross Profit</TableCell>
                      <TableCell align="right">Margin</TableCell>
                      <TableCell align="right">Returns</TableCell>
                      <TableCell align="right">Left</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {rows.map((row) => (
                      <TableRow
                        key={row.sku}
                        hover
                        sx={{ cursor: 'pointer' }}
                        onClick={() => setSelectedSku(row.sku)}
                      >
                        <TableCell sx={{ fontFamily: MONO_FONT_FAMILY, fontSize: '0.78rem', fontWeight: 600 }}>
                          {row.sku}
                        </TableCell>
                        <TableCell sx={{ maxWidth: 260, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          {row.product_name}
                        </TableCell>
                        <TableCell align="right">{row.qty_sold}</TableCell>
                        <TableCell align="right">{formatMoney(row.revenue)}</TableCell>
                        <TableCell align="right">{formatMoney(row.gross_profit)}</TableCell>
                        <TableCell align="right">{formatPercent(row.gross_margin_percent)}</TableCell>
                        <TableCell align="right">{formatPercent(row.return_rate_percent)}</TableCell>
                        <TableCell align="right">{row.inventory_left}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </TableContainer>
              <TablePagination
                component="div"
                count={totalRows}
                page={page}
                onPageChange={(_, p) => setPage(p)}
                rowsPerPage={rowsPerPage}
                onRowsPerPageChange={(e) => {
                  setRowsPerPage(parseInt(e.target.value, 10))
                  setPage(0)
                }}
              />
            </Paper>
          </Box>
        )

      default:
        return null
    }
  }

  return (
    <Box>
      {/* Clean Dashboard Header with Clickable Layout Switcher */}
      <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 2 }} flexWrap="wrap" gap={1}>
        <Box>
          <Typography variant="h5" sx={{ fontSize: '1.28rem', fontWeight: 700, lineHeight: 1.2 }}>
            Dashboard
          </Typography>
          <Button
            size="small"
            variant="text"
            onClick={(e) => setLayoutAnchor(e.currentTarget)}
            endIcon={<ChevronDown size={14} />}
            sx={{
              px: 0.75,
              py: 0.25,
              mt: 0.25,
              ml: -0.75,
              color: 'text.secondary',
              fontSize: '0.78rem',
              fontWeight: 500,
              textTransform: 'none',
              '&:hover': { color: 'text.primary', bgcolor: 'action.hover' },
            }}
          >
            Layout: <Box component="span" sx={{ ml: 0.5, fontWeight: 650, color: 'text.primary' }}>{layoutQuery.data?.name ?? 'AI Default'}</Box>
            <Chip
              size="small"
              label={
                layoutQuery.data?.active_kind === 'ROLE_AI_DEFAULT'
                  ? 'AI Role Default'
                  : layoutQuery.data?.active_kind === 'AI'
                  ? 'AI'
                  : 'Custom'
              }
              color={layoutQuery.data?.active_kind === 'CUSTOM' ? 'default' : 'primary'}
              variant="outlined"
              sx={{ ml: 0.75, height: 18, fontSize: '0.62rem' }}
            />
          </Button>
        </Box>
        <Button
          size="small"
          variant="outlined"
          startIcon={<Settings2 size={14} />}
          onClick={() => setEditOpen(true)}
        >
          Edit Layout
        </Button>
      </Stack>

      {/* Layout Switcher & AI Layout Generator Popover */}
      <Popover
        open={Boolean(layoutAnchor)}
        anchorEl={layoutAnchor}
        onClose={() => setLayoutAnchor(null)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'left' }}
        transformOrigin={{ vertical: 'top', horizontal: 'left' }}
        PaperProps={{ sx: { width: { xs: 320, sm: 370 }, p: 1.75, borderRadius: '10px', mt: 0.5 } }}
      >
        <Typography variant="caption" sx={{ fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.06em', color: 'text.secondary' }}>
          Choose Layout
        </Typography>
        <Stack spacing={0.5} sx={{ mt: 0.75, maxHeight: 230, overflowY: 'auto' }}>
          {(layoutQuery.data?.saved_layouts ?? []).map((item) => {
            const key = item.id != null ? `id-${item.id}` : `preset-${item.preset_key}`
            return (
              <Box
                key={key}
                onClick={() =>
                  selectLayoutMutation.mutate(
                    item.id != null ? { layout_id: item.id } : { preset_key: item.preset_key }
                  )
                }
                sx={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 1,
                  px: 1.1,
                  py: 0.8,
                  borderRadius: '7px',
                  cursor: 'pointer',
                  bgcolor: item.is_active ? alpha(theme.palette.primary.main, 0.1) : 'transparent',
                  border: `1px solid ${item.is_active ? alpha(theme.palette.primary.main, 0.35) : 'transparent'}`,
                  '&:hover': { bgcolor: theme.palette.action.hover },
                }}
              >
                <Box sx={{ minWidth: 0, flex: 1 }}>
                  <Stack direction="row" spacing={0.6} alignItems="center">
                    <Typography variant="body2" fontWeight={item.is_active ? 650 : 550} noWrap sx={{ fontSize: '0.82rem' }}>
                      {item.name}
                    </Typography>
                    <Chip
                      size="small"
                      label={item.kind === 'ROLE_AI_DEFAULT' ? 'Role AI' : item.kind === 'PRESET' ? 'Preset' : item.kind}
                      sx={{ height: 16, fontSize: '0.6rem' }}
                      variant="outlined"
                    />
                  </Stack>
                  {item.description && (
                    <Typography variant="caption" color="text.secondary" noWrap display="block">
                      {item.description}
                    </Typography>
                  )}
                </Box>
                <Stack direction="row" spacing={0.25} alignItems="center">
                  {item.is_active && <Check size={14} color={theme.palette.primary.main} />}
                  {item.id != null && (
                    <IconButton
                      size="small"
                      onClick={(e) => {
                        e.stopPropagation()
                        deleteLayoutMutation.mutate(item.id!)
                      }}
                    >
                      <Trash2 size={12} />
                    </IconButton>
                  )}
                </Stack>
              </Box>
            )
          })}
        </Stack>

        <Divider sx={{ my: 1.5 }} />

        <Stack direction="row" spacing={0.6} alignItems="center" sx={{ mb: 0.75 }}>
          <Sparkles size={13} color={theme.palette.primary.main} />
          <Typography variant="caption" fontWeight={700} color="primary">
            Create Layout with AI Agent
          </Typography>
        </Stack>
        <Stack direction="row" spacing={0.75}>
          <TextField
            size="small"
            fullWidth
            placeholder="e.g. Focus on POs & tasks, hide sales"
            value={aiPrompt}
            onChange={(e) => setAiPrompt(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && aiPrompt.trim().length >= 3) {
                aiGenerateMutation.mutate(aiPrompt.trim())
              }
            }}
          />
          <Button
            size="small"
            variant="contained"
            disabled={aiPrompt.trim().length < 3 || aiGenerateMutation.isPending}
            onClick={() => aiGenerateMutation.mutate(aiPrompt.trim())}
            sx={{ whiteSpace: 'nowrap' }}
          >
            {aiGenerateMutation.isPending ? '...' : 'Create'}
          </Button>
        </Stack>

        <Button
          size="small"
          fullWidth
          variant="text"
          startIcon={<Settings2 size={13} />}
          onClick={() => {
            setLayoutAnchor(null)
            setEditOpen(true)
          }}
          sx={{ mt: 1, justifyContent: 'flex-start' }}
        >
          Customize widgets manually
        </Button>
      </Popover>

      {/* Customizable Widget Grid */}
      <Grid container spacing={2}>
        {activeWidgets.map((w) => {
          const content = renderWidget(w.widget_id)
          if (!content) return null
          return (
            <Grid item xs={12} lg={w.col_span} key={w.widget_id}>
              {content}
            </Grid>
          )
        })}
      </Grid>

      {/* Edit Dashboard Drawer */}
      <Drawer anchor="right" open={editOpen} onClose={() => setEditOpen(false)} PaperProps={{ sx: { width: { xs: '100%', sm: 380 }, p: 2.5 } }}>
        <Typography variant="h6" sx={{ fontWeight: 650, mb: 0.5 }}>
          Customize Dashboard
        </Typography>
        <Typography variant="caption" color="text.secondary" sx={{ mb: 1.5, display: 'block' }}>
          Show, hide, reorder, or resize widgets for your workspace.
        </Typography>
        <TextField
          size="small"
          label="Layout Name"
          value={layoutNameInput}
          onChange={(e) => setLayoutNameInput(e.target.value)}
          fullWidth
          sx={{ mb: 1.5 }}
        />

        <Stack spacing={1.25} sx={{ flex: 1, overflowY: 'auto' }}>
          {draftWidgets.map((w, idx) => {
            const meta = DASHBOARD_WIDGET_META[w.widget_id]
            return (
              <Paper key={w.widget_id} variant="outlined" sx={{ p: 1.25, borderRadius: '8px' }}>
                <Stack direction="row" justifyContent="space-between" alignItems="center">
                  <Box sx={{ minWidth: 0 }}>
                    <Typography variant="body2" fontWeight={650} noWrap>
                      {meta?.title || w.widget_id}
                    </Typography>
                    <Typography variant="caption" color="text.secondary" display="block">
                      Width: {w.col_span === 12 ? 'Full' : 'Half'}
                    </Typography>
                  </Box>
                  <Switch
                    size="small"
                    checked={w.visible}
                    onChange={(_, checked) =>
                      setDraftWidgets((prev) =>
                        prev.map((item) => (item.widget_id === w.widget_id ? { ...item, visible: checked } : item))
                      )
                    }
                  />
                </Stack>
                <Stack direction="row" spacing={0.5} alignItems="center" sx={{ mt: 0.75 }}>
                  <Tooltip title="Move up">
                    <span>
                      <IconButton size="small" disabled={idx === 0} onClick={() => moveWidget(idx, -1)}>
                        <ArrowUp size={13} />
                      </IconButton>
                    </span>
                  </Tooltip>
                  <Tooltip title="Move down">
                    <span>
                      <IconButton size="small" disabled={idx === draftWidgets.length - 1} onClick={() => moveWidget(idx, 1)}>
                        <ArrowDown size={13} />
                      </IconButton>
                    </span>
                  </Tooltip>
                  {meta?.allowHalfWidth && (
                    <Button
                      size="small"
                      variant="text"
                      onClick={() =>
                        setDraftWidgets((prev) =>
                          prev.map((item) =>
                            item.widget_id === w.widget_id ? { ...item, col_span: item.col_span === 12 ? 6 : 12 } : item
                          )
                        )
                      }
                    >
                      Toggle {w.col_span === 12 ? 'Half' : 'Full'}
                    </Button>
                  )}
                </Stack>
              </Paper>
            )
          })}
        </Stack>

        <FormControlLabel
          sx={{ mt: 1 }}
          control={<Checkbox checked={saveAsNewLayout} onChange={(_, c) => setSaveAsNewLayout(c)} />}
          label={<Typography variant="caption">Save as a new layout in switcher</Typography>}
        />
        {layoutQuery.data?.can_save_role_default && (
          <FormControlLabel
            control={<Checkbox checked={saveAsRoleDefault} onChange={(_, c) => setSaveAsRoleDefault(c)} />}
            label={<Typography variant="caption">Save as Role Default layout</Typography>}
          />
        )}

        <Stack direction="row" spacing={1} sx={{ mt: 2 }}>
          <Button
            variant="contained"
            fullWidth
            disabled={saveLayoutMutation.isPending}
            onClick={() =>
              saveLayoutMutation.mutate({
                name: layoutNameInput.trim() || 'Custom Layout',
                widgets: draftWidgets,
                save_as_role_default: saveAsRoleDefault,
                layout_id: saveAsNewLayout ? null : layoutQuery.data?.active_layout_id,
                create_new: saveAsNewLayout || !layoutQuery.data?.active_layout_id,
                kind: 'CUSTOM',
              })
            }
          >
            Save Layout
          </Button>
          <Button
            variant="outlined"
            color="warning"
            onClick={() => resetLayoutMutation.mutate()}
            disabled={resetLayoutMutation.isPending}
          >
            Reset
          </Button>
        </Stack>
      </Drawer>

      {/* SKU Inspector Drawer */}
      <InspectorDrawer
        open={Boolean(selectedSku)}
        onClose={() => setSelectedSku(null)}
        title={selectedSku || ''}
        subtitle={detailQuery.data?.product.product_name}
      >
        {detailQuery.isLoading && <LinearProgress />}
        {detailQuery.data && (
          <Stack spacing={2.5}>
            <Grid container spacing={1.25}>
              <Grid item xs={6}>
                <KpiCard title="Units Sold" value={String(detailQuery.data.product.qty_sold)} icon={<ShoppingBag size={14} />} />
              </Grid>
              <Grid item xs={6}>
                <KpiCard title="Margin" value={formatPercent(detailQuery.data.product.gross_margin_percent)} icon={<Percent size={14} />} tone="success" />
              </Grid>
            </Grid>

            <Box>
              <Typography variant="subtitle2" gutterBottom>
                Recent Orders
              </Typography>
              <Stack spacing={1}>
                {detailQuery.data.recent_orders.map((order) => (
                  <Box key={`${order.order_id}-${order.external_order_id}`} sx={{ borderBottom: `1px solid ${theme.palette.divider}`, pb: 1 }}>
                    <Typography variant="body2" fontWeight={600} sx={{ fontFamily: MONO_FONT_FAMILY, fontSize: '0.78rem' }}>
                      {order.external_order_id}
                    </Typography>
                    <Typography variant="caption" color="text.secondary">
                      {order.platform} · {order.customer} · {order.qty} units · {formatMoney(order.revenue)}
                    </Typography>
                  </Box>
                ))}
              </Stack>
            </Box>

            <Box>
              <Typography variant="subtitle2" gutterBottom>
                Sales Trend
              </Typography>
              <Stack spacing={0.75}>
                {(trendsQuery.data ?? []).slice(-10).map((point) => (
                  <Box key={point.date} sx={{ display: 'grid', gridTemplateColumns: '96px 1fr 36px', gap: 1, alignItems: 'center' }}>
                    <Typography variant="caption" sx={{ fontFamily: MONO_FONT_FAMILY }}>
                      {point.date}
                    </Typography>
                    <Box sx={{ bgcolor: theme.palette.action.hover, height: 7, borderRadius: 999, overflow: 'hidden' }}>
                      <Box sx={{ width: `${Math.min(point.qty_sold * 10, 100)}%`, height: '100%', borderRadius: 999, bgcolor: 'primary.main' }} />
                    </Box>
                    <Typography variant="caption" align="right" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                      {point.qty_sold}
                    </Typography>
                  </Box>
                ))}
              </Stack>
            </Box>
          </Stack>
        )}
        {detailQuery.isError && <Alert severity="error">Failed to load SKU details</Alert>}
      </InspectorDrawer>
    </Box>
  )
}
