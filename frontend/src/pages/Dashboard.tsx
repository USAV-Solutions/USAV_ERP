import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { listPurchaseOrdersPaged } from '../api/purchasing'

import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Divider,
  FormControl,
  Grid,
  InputLabel,
  LinearProgress,
  MenuItem,
  Paper,
  Select,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TablePagination,
  TableRow,
  TextField,
  Typography,
  alpha,
  useTheme,
} from '@mui/material'
import {
  ShoppingBag,
  DollarSign,
  TrendingUp,
  RotateCcw,
  PackageOpen,
  Percent,
  Search,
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
  const isDark = theme.palette.mode === 'dark'
  const accent = theme.palette[tone].main

  return (
    <Card sx={{ height: '100%' }}>
      <CardContent sx={{ p: 2, '&:last-child': { pb: 2 } }}>
        <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', mb: 1.25 }}>
          <Typography
            variant="caption"
            color="text.secondary"
            noWrap
            sx={{ fontWeight: 550, fontSize: '0.76rem' }}
          >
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
              backgroundColor: alpha(accent, isDark ? 0.16 : 0.1),
              color: accent,
              flexShrink: 0,
            }}
          >
            {icon}
          </Box>
        </Box>
        <Typography
          variant="h5"
          noWrap
          sx={{
            fontWeight: 700,
            fontSize: '1.35rem',
            letterSpacing: '-0.025em',
            fontVariantNumeric: 'tabular-nums',
          }}
        >
          {value}
        </Typography>
        {subvalue && (
          <Typography variant="caption" color="text.secondary" noWrap sx={{ display: 'block', mt: 0.35 }}>
            {subvalue}
          </Typography>
        )}
      </CardContent>
    </Card>
  )
}

function TopProductsChart({ rows }: { rows: BestSellingProductRow[] }) {
  const theme = useTheme()
  const topRows = rows.slice(0, 10)
  const maxQty = Math.max(...topRows.map((row) => row.qty_sold), 1)

  return (
    <Paper sx={{ p: 2.25, height: '100%', borderRadius: '10px' }}>
      <Typography variant="subtitle2" sx={{ fontSize: '0.9rem', mb: 1.75 }}>
        Top 10 by Quantity
      </Typography>
      <Stack spacing={1.25}>
        {topRows.map((row) => (
          <Box
            key={`${row.sku}-${row.platform}`}
            sx={{
              display: 'grid',
              gridTemplateColumns: 'minmax(120px, 190px) 1fr 48px',
              gap: 1.25,
              alignItems: 'center',
            }}
          >
            <Typography
              variant="body2"
              noWrap
              title={row.sku}
              sx={{ fontFamily: MONO_FONT_FAMILY, fontSize: '0.76rem', color: 'text.primary' }}
            >
              {row.sku}
            </Typography>
            <Box
              sx={{
                bgcolor: theme.palette.action.hover,
                height: 8,
                borderRadius: 999,
                overflow: 'hidden',
              }}
            >
              <Box
                sx={{
                  width: `${(row.qty_sold / maxQty) * 100}%`,
                  height: '100%',
                  borderRadius: 999,
                  bgcolor: 'primary.main',
                  transition: 'width 0.25s ease',
                }}
              />
            </Box>
            <Typography
              variant="body2"
              align="right"
              sx={{ fontVariantNumeric: 'tabular-nums', fontWeight: 600, fontSize: '0.8rem' }}
            >
              {row.qty_sold}
            </Typography>
          </Box>
        ))}
        {topRows.length === 0 && (
          <Typography variant="body2" color="text.secondary">
            No data
          </Typography>
        )}
      </Stack>
    </Paper>
  )
}

export default function Dashboard() {
  const theme = useTheme()
  const navigate = useNavigate()
  const [startDate, setStartDate] = useState(dateDaysAgo(30))
  const [endDate, setEndDate] = useState(new Date().toISOString().slice(0, 10))
  const [platform, setPlatform] = useState('')
  const [search, setSearch] = useState('')
  const [appliedSearch, setAppliedSearch] = useState('')
  const [sortBy, setSortBy] = useState<BestSellingSortBy>('qty_sold')
  const [page, setPage] = useState(0)
  const [rowsPerPage, setRowsPerPage] = useState(25)
  const [selectedSku, setSelectedSku] = useState<string | null>(null)

  const filters = useMemo(() => ({
    startDate,
    endDate,
    platform: platform || undefined,
  }), [endDate, platform, startDate])

  const productsFilters = useMemo(() => ({
    ...filters,
    search: appliedSearch || undefined,
    sortBy,
    sortDir: 'desc' as const,
    limit: rowsPerPage,
    offset: page * rowsPerPage,
  }), [appliedSearch, filters, page, rowsPerPage, sortBy])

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
  const totalRows = productsQuery.data?.total ?? 0
  const loading = summaryQuery.isLoading || productsQuery.isLoading

  return (
    <Box>
      {/* Compact Filter Bar */}
      <Paper sx={{ p: 1.75, mb: 2.5, borderRadius: '10px' }}>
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

      {/* KPI Metric Strip */}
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

      <Stack spacing={1} sx={{ mb: 2.5 }}>
        {delayedPurchasesQuery.data && delayedPurchasesQuery.data.length > 0 && (
          <Alert
            severity="warning"
            sx={{ borderRadius: '8px' }}
            action={
              <Button
                color="inherit"
                size="small"
                onClick={() => navigate('/purchasing?filter=delayed')}
              >
                View Orders
              </Button>
            }
          >
            There {delayedPurchasesQuery.data.length === 1 ? 'is 1 purchase order' : `are ${delayedPurchasesQuery.data.length} purchase orders`} that have been in 'UNRECEIVED' status for over 6 days.
          </Alert>
        )}
        {summary?.warnings.map((warning) => (
          <Alert severity={warning.severity} key={warning.code} sx={{ borderRadius: '8px' }}>
            {warning.message} ({warning.count})
          </Alert>
        ))}
      </Stack>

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
              {platformQuery.data?.length === 0 && (
                <Typography variant="body2" color="text.secondary">
                  No data
                </Typography>
              )}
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
        <Divider />
        <TableContainer>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Rank</TableCell>
                <TableCell>SKU</TableCell>
                <TableCell>Product</TableCell>
                <TableCell>Platform</TableCell>
                <TableCell align="right">Qty</TableCell>
                <TableCell align="right">Revenue</TableCell>
                <TableCell align="right">ASP</TableCell>
                <TableCell align="right">Cost</TableCell>
                <TableCell align="right">Gross Profit</TableCell>
                <TableCell align="right">Margin</TableCell>
                <TableCell align="right">Returns</TableCell>
                <TableCell align="right">Inventory</TableCell>
                <TableCell>Status</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {rows.map((row) => (
                <TableRow
                  hover
                  key={`${row.rank}-${row.sku}-${row.platform}`}
                  onClick={() => setSelectedSku(row.sku)}
                  selected={selectedSku === row.sku}
                  sx={{ cursor: 'pointer' }}
                >
                  <TableCell sx={{ color: 'text.secondary', fontWeight: 600 }}>{row.rank}</TableCell>
                  <TableCell sx={{ whiteSpace: 'nowrap', fontFamily: MONO_FONT_FAMILY, fontSize: '0.78rem', fontWeight: 550 }}>
                    {row.sku}
                  </TableCell>
                  <TableCell sx={{ minWidth: 220 }}>{row.product_name}</TableCell>
                  <TableCell>{row.platform}</TableCell>
                  <TableCell align="right">{row.qty_sold}</TableCell>
                  <TableCell align="right">{formatMoney(row.revenue)}</TableCell>
                  <TableCell align="right">{formatMoney(row.average_selling_price)}</TableCell>
                  <TableCell align="right">{formatMoney(row.cost_of_goods_sold)}</TableCell>
                  <TableCell align="right" sx={{ fontWeight: 600 }}>{formatMoney(row.gross_profit)}</TableCell>
                  <TableCell align="right">{formatPercent(row.gross_margin_percent)}</TableCell>
                  <TableCell align="right">
                    {row.return_qty} ({formatPercent(row.return_rate_percent)})
                  </TableCell>
                  <TableCell align="right">{row.inventory_left}</TableCell>
                  <TableCell sx={{ minWidth: 170 }}>
                    <Stack direction="row" spacing={0.5} flexWrap="wrap" useFlexGap>
                      {row.status_badges.map((badge) => (
                        <Chip key={badge} label={badge} size="small" />
                      ))}
                    </Stack>
                  </TableCell>
                </TableRow>
              ))}
              {rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={13}>
                    <Typography variant="body2" color="text.secondary" align="center" sx={{ py: 4 }}>
                      No data
                    </Typography>
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </TableContainer>
        <TablePagination
          component="div"
          count={totalRows}
          page={page}
          onPageChange={(_, nextPage) => setPage(nextPage)}
          rowsPerPage={rowsPerPage}
          onRowsPerPageChange={(event) => {
            setRowsPerPage(parseInt(event.target.value, 10))
            setPage(0)
          }}
          rowsPerPageOptions={[10, 25, 50, 100]}
        />
      </Paper>

      <InspectorDrawer
        open={Boolean(selectedSku)}
        onClose={() => setSelectedSku(null)}
        title={detailQuery.data?.product.sku ?? selectedSku ?? 'SKU Details'}
        subtitle={detailQuery.data?.product.product_name}
        width={520}
      >
        {detailQuery.isLoading && <LinearProgress />}
        {detailQuery.data && (
          <Stack spacing={2.5}>
            <Grid container spacing={1.5}>
              <Grid item xs={6}>
                <KpiCard
                  title="Qty Sold"
                  value={String(detailQuery.data.product.qty_sold)}
                  icon={<ShoppingBag size={15} strokeWidth={1.85} />}
                />
              </Grid>
              <Grid item xs={6}>
                <KpiCard
                  title="Gross Margin"
                  value={formatPercent(detailQuery.data.product.gross_margin_percent)}
                  icon={<Percent size={15} strokeWidth={1.85} />}
                  tone="success"
                />
              </Grid>
            </Grid>

            <Box>
              <Typography variant="subtitle2" gutterBottom>
                Platform Split
              </Typography>
              <Stack spacing={0.85}>
                {detailQuery.data.platform_breakdown.map((row) => (
                  <Box
                    key={row.platform}
                    sx={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      gap: 2,
                      py: 0.65,
                      borderBottom: `1px solid ${theme.palette.divider}`,
                    }}
                  >
                    <Typography variant="body2" fontWeight={550}>{row.platform}</Typography>
                    <Typography variant="body2" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                      {row.qty_sold} units · {formatMoney(row.revenue)}
                    </Typography>
                  </Box>
                ))}
              </Stack>
            </Box>

            <Box>
              <Typography variant="subtitle2" gutterBottom>
                Recent Orders
              </Typography>
              <Stack spacing={1}>
                {detailQuery.data.recent_orders.map((order) => (
                  <Box
                    key={`${order.order_id}-${order.external_order_id}`}
                    sx={{ borderBottom: `1px solid ${theme.palette.divider}`, pb: 1 }}
                  >
                    <Typography
                      variant="body2"
                      fontWeight={600}
                      sx={{ fontFamily: MONO_FONT_FAMILY, fontSize: '0.78rem' }}
                    >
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
                  <Box
                    key={point.date}
                    sx={{ display: 'grid', gridTemplateColumns: '96px 1fr 36px', gap: 1, alignItems: 'center' }}
                  >
                    <Typography variant="caption" sx={{ fontFamily: MONO_FONT_FAMILY }}>
                      {point.date}
                    </Typography>
                    <Box
                      sx={{
                        bgcolor: theme.palette.action.hover,
                        height: 7,
                        borderRadius: 999,
                        overflow: 'hidden',
                      }}
                    >
                      <Box
                        sx={{
                          width: `${Math.min(point.qty_sold * 10, 100)}%`,
                          height: '100%',
                          borderRadius: 999,
                          bgcolor: 'primary.main',
                        }}
                      />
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
