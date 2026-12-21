/**
 * OrdersManagement – the main Orders page.
 *
 * Layout:
 *   - Sync status banner (platform states + aggregate counters)
 *   - Filter bar: platform, order status, item status, search
 *   - Paginated MUI Table of OrderBrief rows with expandable item rows
 *   - OrderSyncButton in the header
 */
import { useState, Fragment, useRef } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  Box,
  Typography,
  Paper,
  Chip,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  CircularProgress,
  Select,
  Menu,
  MenuItem,
  FormControl,
  InputLabel,
  Alert,
  Tooltip,
  IconButton,
  Stack,
  Collapse,
  Snackbar,
  Button,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  LinearProgress,
  TextField,
  List,
  ListItem,
  ListItemIcon,
  ListItemText,
  Popover,
  Divider,
} from '@mui/material'
import {
  Refresh,
  KeyboardArrowDown,
  KeyboardArrowUp,
  CloudSync,
  FilterList,
  NoteAlt,
  ArrowDropDown,
  Sync,
  DateRange,
  CheckCircle,
  Error as ErrorIcon,
  UploadFile,
} from '@mui/icons-material'
import { useQuery, useQueryClient, useMutation } from '@tanstack/react-query'

import { listOrders, getSyncStatus, refreshUnmatchedItemMatching, syncOrders, syncOrdersRange, updateOrderStatus, updateShippingStatus, deleteOrder, importOrdersFromFile, importTrackingFromLink } from '../api/orders'
import { forceSyncOrder, getOrderSyncStatuses } from '../api/sync'
import type {
  OrderBrief,
  OrderListResponse,
  OrderPlatform,
  OrderStatus,
  OrderItemStatus,
  ShippingStatus,
  SyncStatusResponse,
  SyncResponse,
  OrderFulfillmentChannel,
  ZohoSyncStatus,
} from '../types/orders'

import OrderImportButton from '../components/orders/OrderImportButton'
import OrderListPanel from '../components/orders/OrderListPanel'
import OrderItemsPanel from '../components/orders/OrderItemsPanel'
import OrderSummaryCards from '../components/common/OrderSummaryCards'
import { useAuth } from '../hooks/useAuth'
import SearchField from '../components/common/SearchField'
import { useDebouncedValue } from '../hooks/useDebouncedValue'
import LongPressTableRow from '../components/common/LongPressTableRow'
import HoldActionPromptDialog from '../components/common/HoldActionPromptDialog'
import ZohoSyncStatusChip from '../components/common/ZohoSyncStatusChip'
import TrackingSyncButton from '../components/tracking/TrackingSyncButton'
import TablePaginationWithPageJump from '../components/common/TablePaginationWithPageJump'

// ── Label maps ───────────────────────────────────────────────────────

const PLATFORM_LABELS: Record<OrderPlatform, string> = {
  AMAZON: 'Amazon',
  AMAZON_RENEW: 'Amazon Renew',
  AMAZON_FBA: 'Amazon FBA',
  EBAY_MEKONG: 'eBay Mekong',
  EBAY_USAV: 'eBay USAV',
  EBAY_DRAGON: 'eBay Dragon',
  EBAY_PURCHASING: 'eBay Purchasing',
  ECWID: 'Ecwid',
  SHOPIFY: 'Shopify',
  WALMART: 'Walmart',
  WALK_IN: 'Walk-in',
  ZOHO: 'Zoho',
  MANUAL: 'Manual',
}

const ORDER_STATUS_OPTIONS: OrderStatus[] = [
  'PENDING',
  'PROCESSING',
  'READY_TO_SHIP',
  'SHIPPED',
  'DELIVERED',
  'CANCELLED',
  'REFUNDED',
  'ON_HOLD',
  'ERROR',
]

const ITEM_STATUS_OPTIONS: OrderItemStatus[] = [
  'UNMATCHED',
  'MATCHED',
  'ALLOCATED',
  'SHIPPED',
  'CANCELLED',
]

const SHIPPING_STATUS_OPTIONS: ShippingStatus[] = [
  'PENDING',
  'ON_HOLD',
  'CANCELLED',
  'PACKED',
  'SHIPPING',
  'DELIVERED',
  'RETURNED',
  'REFUNDED',
]

const SORT_BY_OPTIONS = [
  { value: 'ordered_at', label: 'Ordered At' },
  { value: 'created_at', label: 'Created At' },
  { value: 'total_amount', label: 'Total Amount' },
  { value: 'external_order_id', label: 'External Order ID' },
] as const

const SYNC_PLATFORM_OPTIONS = [
  { value: '', label: 'All Configured Platforms' },
  { value: 'ECWID', label: 'Ecwid' },
  { value: 'EBAY_MEKONG', label: 'eBay Mekong' },
  { value: 'EBAY_USAV', label: 'eBay USAV' },
  { value: 'EBAY_DRAGON', label: 'eBay Dragon' },
  { value: 'AMAZON', label: 'Amazon' },
  { value: 'SHOPIFY', label: 'Shopify' },
  { value: 'WALMART', label: 'Walmart' },
] as const

const ZOHO_SYNC_COLOR: Record<ZohoSyncStatus, 'default' | 'success' | 'error' | 'warning'> = {
  PENDING: 'warning',
  QUEUED: 'warning',
  SYNCING: 'warning',
  DIRTY: 'warning',
  SYNCED: 'success',
  ERROR: 'error',
}

const VIEW_TO_CHANNEL: Record<'self' | 'fba', OrderFulfillmentChannel> = {
  self: 'SELF_FULFILLED',
  fba: 'AMAZON_FBA',
}

// ── Component ────────────────────────────────────────────────────────

export default function OrdersManagement() {
  const queryClient = useQueryClient()
  const { hasRole } = useAuth()
  const [searchParams, setSearchParams] = useSearchParams()
  const rawView = searchParams.get('view')
  const orderView: 'self' | 'fba' | 'order_list' =
    rawView === 'fba' ? 'fba' : rawView === 'order_list' ? 'order_list' : 'self'
  const fulfillmentChannel = VIEW_TO_CHANNEL[orderView === 'fba' ? 'fba' : 'self']

  // Pagination
  const [page, setPage] = useState(0)
  const [rowsPerPage, setRowsPerPage] = useState(50)

  // Filters
  const [platformFilter, setPlatformFilter] = useState<OrderPlatform | ''>('')
  const [statusFilter, setStatusFilter] = useState<OrderStatus | ''>('')
  const [shippingStatusFilter, setShippingStatusFilter] = useState<ShippingStatus | ''>('')
  const [itemStatusFilter, setItemStatusFilter] = useState<OrderItemStatus | ''>('')
  const [zohoSyncFilter, setZohoSyncFilter] = useState<ZohoSyncStatus | ''>('')
  const [sourceFilter, setSourceFilter] = useState('')
  const [orderedFromFilter, setOrderedFromFilter] = useState('')
  const [orderedToFilter, setOrderedToFilter] = useState('')
  const [sortBy, setSortBy] = useState<(typeof SORT_BY_OPTIONS)[number]['value']>('ordered_at')
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc')
  const [searchInput, setSearchInput] = useState('')
  const debouncedSearch = useDebouncedValue(searchInput, 250)
  const [priceSearch, setPriceSearch] = useState('')
  const [priceRange, setPriceRange] = useState('0')
  const debouncedPriceSearch = useDebouncedValue(priceSearch, 250)
  const debouncedPriceRange = useDebouncedValue(priceRange, 250)
  const priceSearchValue =
    debouncedPriceSearch.trim() !== '' && Number.isFinite(Number(debouncedPriceSearch))
      ? Number(debouncedPriceSearch)
      : undefined
  const priceRangeValue =
    priceSearchValue !== undefined ? Number(debouncedPriceRange || '0') || 0 : undefined
  const [filtersDialogOpen, setFiltersDialogOpen] = useState(false)

  // Header filter anchor elements
  const [platformAnchorEl, setPlatformAnchorEl] = useState<null | HTMLElement>(null)
  const [shippingStatusAnchorEl, setShippingStatusAnchorEl] = useState<null | HTMLElement>(null)
  const [zohoSyncAnchorEl, setZohoSyncAnchorEl] = useState<null | HTMLElement>(null)
  const [unmatchedAnchorEl, setUnmatchedAnchorEl] = useState<null | HTMLElement>(null)
  const [dateAnchorEl, setDateAnchorEl] = useState<null | HTMLElement>(null)

  // Expanded order rows
  const [expandedOrderId, setExpandedOrderId] = useState<number | null>(null)

  // Force-sync state
  const [syncingOrderId, setSyncingOrderId] = useState<number | null>(null)
  const [snackbarOpen, setSnackbarOpen] = useState(false)
  const [snackbarMessage, setSnackbarMessage] = useState('')
  const [snackbarSeverity, setSnackbarSeverity] = useState<'success' | 'error'>('success')
  const [shippingUpdatingId, setShippingUpdatingId] = useState<number | null>(null)
  const [holdPromptOpen, setHoldPromptOpen] = useState(false)
  const [selectedOrder, setSelectedOrder] = useState<OrderBrief | null>(null)
  const [editOrderStatus, setEditOrderStatus] = useState<OrderStatus>('PENDING')
  const [editShippingStatus, setEditShippingStatus] = useState<ShippingStatus>('PENDING')
  const [editTrackingNumber, setEditTrackingNumber] = useState('')
  const [editNotes, setEditNotes] = useState('')

  // Bulk Zoho sync (matched orders only)
  const [bulkDialogOpen, setBulkDialogOpen] = useState(false)
  const [bulkLoading, setBulkLoading] = useState(false)
  const [bulkError, setBulkError] = useState<string | null>(null)
  const [bulkTotal, setBulkTotal] = useState(0)
  const [bulkProgress, setBulkProgress] = useState({ queued: 0, success: 0, failed: 0 })
  const [bulkDone, setBulkDone] = useState(false)
  const [bulkFromDate, setBulkFromDate] = useState('')
  const [bulkToDate, setBulkToDate] = useState('')
  const [bulkFailureDetails, setBulkFailureDetails] = useState<string[]>([])
  const [saleActionsAnchorEl, setSaleActionsAnchorEl] = useState<null | HTMLElement>(null)

  const [rangeSyncDialogOpen, setRangeSyncDialogOpen] = useState(false)
  const [rangeSyncLoading, setRangeSyncLoading] = useState(false)
  const [rangeSyncError, setRangeSyncError] = useState<string | null>(null)
  const [rangeSyncSince, setRangeSyncSince] = useState('')
  const [rangeSyncUntil, setRangeSyncUntil] = useState('')
  const [rangeSyncProgress, setRangeSyncProgress] = useState({ queued: 0, syncing: 0, success: 0, failed: 0 })
  const [rangeSyncTotal, setRangeSyncTotal] = useState(0)
  const [rangeSyncDone, setRangeSyncDone] = useState(false)
  const [rangeSyncFailureDetails, setRangeSyncFailureDetails] = useState<string[]>([])
  const [trackingUploadDialogOpen, setTrackingUploadDialogOpen] = useState(false)
  const [trackingSheetUrl, setTrackingSheetUrl] = useState<string>('')
  const shippingStatusUploadInputRef = useRef<HTMLInputElement>(null)

  // ── Queries ──────────────────────────────────────────────────────

  const {
    data: ordersData,
    isLoading: ordersLoading,
  } = useQuery<OrderListResponse>({
    queryKey: [
      'orders',
      page,
      rowsPerPage,
      fulfillmentChannel,
      platformFilter,
      statusFilter,
      shippingStatusFilter,
      itemStatusFilter,
      zohoSyncFilter,
      sourceFilter,
      orderedFromFilter,
      orderedToFilter,
      sortBy,
      sortDir,
      debouncedSearch,
      priceSearchValue,
      priceRangeValue,
    ],
    queryFn: () =>
      listOrders({
        total_amount: priceSearchValue,
        total_amount_range: priceRangeValue,
        skip: page * rowsPerPage,
        limit: rowsPerPage,
        platform: platformFilter || undefined,
        fulfillment_channel: fulfillmentChannel,
        status: statusFilter || undefined,
        shipping_status: shippingStatusFilter || undefined,
        item_status: itemStatusFilter || undefined,
        zoho_sync_status: zohoSyncFilter || undefined,
        source: sourceFilter || undefined,
        ordered_at_from: orderedFromFilter ? new Date(`${orderedFromFilter}T00:00:00`).toISOString() : undefined,
        ordered_at_to: orderedToFilter ? new Date(`${orderedToFilter}T23:59:59.999`).toISOString() : undefined,
        sort_by: sortBy,
        sort_dir: sortDir,
        search: debouncedSearch || undefined,
      }),
  })

  const { data: orderSummary } = useQuery({
    queryKey: [
      'orders-summary',
      fulfillmentChannel,
      platformFilter,
      statusFilter,
      shippingStatusFilter,
      itemStatusFilter,
      zohoSyncFilter,
      sourceFilter,
      orderedFromFilter,
      orderedToFilter,
      debouncedSearch,
      priceSearchValue,
      priceRangeValue,
    ],
    queryFn: async () => {
      const params = {
        total_amount: priceSearchValue,
        total_amount_range: priceRangeValue,
        fulfillment_channel: fulfillmentChannel,
        platform: platformFilter || undefined,
        status: statusFilter || undefined,
        shipping_status: shippingStatusFilter || undefined,
        item_status: itemStatusFilter || undefined,
        zoho_sync_status: zohoSyncFilter || undefined,
        source: sourceFilter || undefined,
        ordered_at_from: orderedFromFilter ? new Date(`${orderedFromFilter}T00:00:00`).toISOString() : undefined,
        ordered_at_to: orderedToFilter ? new Date(`${orderedToFilter}T23:59:59.999`).toISOString() : undefined,
        search: debouncedSearch || undefined,
      } as const

      const pageSize = 500
      let skip = 0
      let totalOrders = 0
      let unmatchedOrders = 0
      let unmatchedItems = 0

      // eslint-disable-next-line no-constant-condition
      while (true) {
        const batch = await listOrders({ ...params, skip, limit: pageSize })
        if (skip === 0) {
          totalOrders = batch.total
        }
        unmatchedOrders += batch.items.filter((order) => order.unmatched_count > 0).length
        unmatchedItems += batch.items.reduce((sum, order) => sum + order.unmatched_count, 0)
        if (batch.items.length < pageSize) {
          break
        }
        skip += pageSize
      }

      return { totalOrders, unmatchedOrders, unmatchedItems }
    },
  })

  // ── Handlers ─────────────────────────────────────────────────────

  const forceSyncMutation = useMutation({
    mutationFn: (orderId: number) => forceSyncOrder(orderId),
    onMutate: (orderId) => setSyncingOrderId(orderId),
    onSuccess: (_data, orderId) => {
      setSnackbarSeverity('success')
      setSnackbarMessage(`Order #${orderId} queued for Zoho sync.`)
      setSnackbarOpen(true)
      setSyncingOrderId(null)
    },
    onError: (error: { response?: { data?: { detail?: string } }; message?: string }, orderId) => {
      const detail = error.response?.data?.detail || error.message || 'Force sync failed.'
      setSnackbarSeverity('error')
      setSnackbarMessage(`Order #${orderId}: ${detail}`)
      setSnackbarOpen(true)
      setSyncingOrderId(null)
    },
  })

  const updateShippingMutation = useMutation({
    mutationFn: ({ orderId, shipping_status }: { orderId: number; shipping_status: ShippingStatus }) =>
      updateShippingStatus(orderId, { shipping_status }),
    onMutate: ({ orderId }) => setShippingUpdatingId(orderId),
    onSuccess: () => {
      setSnackbarSeverity('success')
      setSnackbarMessage('Shipping status updated — Zoho sync queued.')
      setSnackbarOpen(true)
      queryClient.invalidateQueries({ queryKey: ['orders'] })
    },
    onError: (error: { response?: { data?: { detail?: string } }; message?: string }) => {
      const detail = error.response?.data?.detail || error.message || 'Update failed.'
      setSnackbarSeverity('error')
      setSnackbarMessage(detail)
      setSnackbarOpen(true)
    },
    onSettled: () => setShippingUpdatingId(null),
  })




  const refreshMatchingMutation = useMutation({
    mutationFn: refreshUnmatchedItemMatching,
    onSuccess: async (data) => {
      setSnackbarSeverity('success')
      setSnackbarMessage(`Refresh matching done. Checked ${data.checked_items}, matched ${data.matched_items}.`)
      setSnackbarOpen(true)
      await queryClient.invalidateQueries({ queryKey: ['orders'] })
      await queryClient.invalidateQueries({ queryKey: ['syncStatus'] })
    },
    onError: (error: { response?: { data?: { detail?: string } }; message?: string }) => {
      const detail = error.response?.data?.detail || error.message || 'Refresh matching failed.'
      setSnackbarSeverity('error')
      setSnackbarMessage(detail)
      setSnackbarOpen(true)
    },
  })

  const trackingUploadMutation = useMutation({
    mutationFn: () => {
      if (!trackingSheetUrl) {
        throw new Error('Please enter the Google Sheets link.')
      }
      return importTrackingFromLink(trackingSheetUrl)
    },
    onSuccess: async (data) => {
      const summary = [
        `Updated ${data.new_orders} order(s).`,
        `Rows seen: ${data.source_rows_seen}.`,
        `Skipped: ${data.source_rows_skipped}.`,
      ]
      if (data.skipped_duplicates > 0) {
        summary.push(`Duplicate tracking skipped: ${data.skipped_duplicates}.`)
      }
      setSnackbarSeverity('success')
      setSnackbarMessage(summary.join(' '))
      setSnackbarOpen(true)
      setTrackingUploadDialogOpen(false)
      setTrackingSheetUrl('')
      await queryClient.invalidateQueries({ queryKey: ['orders'] })
      await queryClient.invalidateQueries({ queryKey: ['syncStatus'] })
    },
    onError: (error: { response?: { data?: { detail?: string } }; message?: string }) => {
      const detail = error.response?.data?.detail || error.message || 'Tracking sync failed.'
      setSnackbarSeverity('error')
      setSnackbarMessage(detail)
      setSnackbarOpen(true)
    },
  })

  const shippingStatusUploadMutation = useMutation({
    mutationFn: (file: File) => importOrdersFromFile('SHIPPING_STATUS_CSV', file),
    onSuccess: async (data) => {
      const summary = [
        `Updated ${data.new_orders} order(s).`,
        `Rows seen: ${data.source_rows_seen}.`,
        `Skipped: ${data.source_rows_skipped}.`,
      ]
      setSnackbarSeverity('success')
      setSnackbarMessage(summary.join(' '))
      setSnackbarOpen(true)
      await queryClient.invalidateQueries({ queryKey: ['orders'] })
    },
    onError: (error: { response?: { data?: { detail?: string } }; message?: string }) => {
      const detail = error.response?.data?.detail || error.message || 'Shipping status upload failed.'
      setSnackbarSeverity('error')
      setSnackbarMessage(detail)
      setSnackbarOpen(true)
    },
  })

  const handleShippingStatusFileUpload = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (file) {
      shippingStatusUploadMutation.mutate(file)
    }
    if (shippingStatusUploadInputRef.current) {
      shippingStatusUploadInputRef.current.value = ''
    }
    handleCloseSaleActionsMenu()
  }

  const saveHoldOrderMutation = useMutation({
    mutationFn: async () => {
      if (!selectedOrder) {
        throw new Error('No order selected')
      }

      await updateOrderStatus(selectedOrder.id, {
        status: editOrderStatus,
        notes: editNotes,
      })

      await updateShippingStatus(selectedOrder.id, {
        shipping_status: editShippingStatus,
        tracking_number: editTrackingNumber.trim() || undefined,
      })
    },
    onSuccess: async () => {
      setSnackbarSeverity('success')
      setSnackbarMessage('Order updated successfully.')
      setSnackbarOpen(true)
      setHoldPromptOpen(false)
      setSelectedOrder(null)
      await queryClient.invalidateQueries({ queryKey: ['orders'] })
    },
    onError: (error: { response?: { data?: { detail?: string } }; message?: string }) => {
      const detail = error.response?.data?.detail || error.message || 'Order update failed.'
      setSnackbarSeverity('error')
      setSnackbarMessage(detail)
      setSnackbarOpen(true)
    },
  })

  const deleteOrderMutation = useMutation({
    mutationFn: () => {
      if (!selectedOrder) {
        throw new Error('No order selected')
      }
      return deleteOrder(selectedOrder.id)
    },
    onSuccess: async () => {
      setSnackbarSeverity('success')
      setSnackbarMessage('Order deleted successfully.')
      setSnackbarOpen(true)
      setHoldPromptOpen(false)
      setSelectedOrder(null)
      await queryClient.invalidateQueries({ queryKey: ['orders'] })
      await queryClient.invalidateQueries({ queryKey: ['syncStatus'] })
    },
    onError: (error: { response?: { data?: { detail?: string } }; message?: string }) => {
      const detail = error.response?.data?.detail || error.message || 'Order delete failed.'
      setSnackbarSeverity('error')
      setSnackbarMessage(detail)
      setSnackbarOpen(true)
    },
  })

  const openHoldPrompt = (order: OrderBrief) => {
    setSelectedOrder(order)
    setEditOrderStatus(order.status)
    setEditShippingStatus(order.shipping_status)
    setEditTrackingNumber(order.tracking_number || '')
    setEditNotes('')
    setHoldPromptOpen(true)
  }

  const handleForceSync = (orderId: number, e: React.MouseEvent) => {
    e.stopPropagation() // prevent row expand
    forceSyncMutation.mutate(orderId)
  }

  const isSaleActionsMenuOpen = Boolean(saleActionsAnchorEl)

  const handleOpenSaleActionsMenu = (event: React.MouseEvent<HTMLButtonElement>) => {
    setSaleActionsAnchorEl(event.currentTarget)
  }

  const handleCloseSaleActionsMenu = () => {
    setSaleActionsAnchorEl(null)
  }


  const handleCloseRangeSyncDialog = () => {
    setRangeSyncDialogOpen(false)
    setRangeSyncLoading(false)
  }

  const handleRangeSync = async () => {
    if (!rangeSyncSince || !rangeSyncUntil) {
      setRangeSyncError('Please select both Start and End date/time before starting sync.')
      return
    }

    const startDate = new Date(rangeSyncSince)
    const endDate = new Date(rangeSyncUntil)

    if (Number.isNaN(startDate.getTime()) || Number.isNaN(endDate.getTime())) {
      setRangeSyncError('Invalid date format.')
      return
    }

    if (startDate > endDate) {
      setRangeSyncError('Start date must be before End date.')
      return
    }

    setRangeSyncLoading(true)
    setRangeSyncError(null)
    setRangeSyncDone(false)
    setRangeSyncTotal(0)
    setRangeSyncProgress({ queued: 0, syncing: 0, success: 0, failed: 0 })
    setRangeSyncFailureDetails([])

    try {
      const pageSize = 500
      let skip = 0
      let eligibleIds: number[] = []

      while (true) {
        const batch = await listOrders({ skip, limit: pageSize, zoho_sync_status: 'DIRTY', fulfillment_channel: fulfillmentChannel })
        const matched = batch.items
          .filter((o) => {
            if (!o.ordered_at) {
              return false
            }

            const orderedAt = new Date(o.ordered_at)
            if (Number.isNaN(orderedAt.getTime())) {
              return false
            }

            return orderedAt >= startDate && orderedAt <= endDate
          })
          .map((o) => o.id)
        eligibleIds = eligibleIds.concat(matched)

        if (batch.items.length < pageSize || eligibleIds.length >= 2000) {
          break
        }
        skip += pageSize
      }

      setRangeSyncTotal(eligibleIds.length)

      if (!eligibleIds.length) {
        setRangeSyncDone(true)
        setRangeSyncLoading(false)
        return
      }

      let queued = 0
      let success = 0
      let failed = 0
      const queuedIds: number[] = []
      const queueFailureDetails: string[] = []

      for (const id of eligibleIds) {
        try {
          await forceSyncOrder(id)
          queued += 1
          queuedIds.push(id)
          setRangeSyncProgress({ queued, syncing: 0, success, failed })
        } catch (err: unknown) {
          queued += 1
          failed += 1
          setRangeSyncProgress({ queued, syncing: 0, success, failed })

          const detail = getErrorMessage(err)
          queueFailureDetails.push(`Order #${id}: ${detail}`)
          setRangeSyncFailureDetails((prev) => {
            if (prev.length >= 100) {
              return prev
            }
            return [...prev, `Order #${id}: ${detail}`]
          })
        }
      }

      let completed = false

      if (!queuedIds.length) {
        setRangeSyncError(`${failed} order(s) failed to queue for Zoho sync.`)
        setRangeSyncDone(true)
        return
      }

      for (let attempt = 0; attempt < 30; attempt += 1) {
        const statuses = await getOrderSyncStatuses(queuedIds)
        const statusesById = new Map(statuses.map((item) => [item.id, item]))
        let currentlyQueued = 0
        let syncing = 0
        let synced = 0
        let syncErrors = failed
        const failureDetails: string[] = []

        for (const id of queuedIds) {
          const syncStatus = statusesById.get(id)
          if (!syncStatus) {
            syncErrors += 1
            failureDetails.push(`Order #${id}: status record not found.`)
            continue
          }

          if (syncStatus.status === 'SYNCED') {
            synced += 1
          } else if (syncStatus.status === 'ERROR') {
            syncErrors += 1
            failureDetails.push(`Order #${id}: ${syncStatus.error || 'Zoho sync failed.'}`)
          } else if (syncStatus.status === 'QUEUED') {
            currentlyQueued += 1
          } else {
            syncing += 1
          }
        }

        success = synced
        failed = syncErrors
        setRangeSyncProgress({ queued: currentlyQueued, syncing, success, failed })
        setRangeSyncFailureDetails([...queueFailureDetails, ...failureDetails].slice(0, 100))
        await queryClient.invalidateQueries({ queryKey: ['orders'] })

        if (currentlyQueued === 0 && syncing === 0) {
          completed = true
          break
        }

        await new Promise((resolve) => window.setTimeout(resolve, 1000))
      }

      if (!completed) {
        setRangeSyncError('Some orders are still queued or syncing. Their current status remains visible in the Zoho Sync column.')
      } else if (failed > 0) {
        setRangeSyncError(`${failed} order(s) failed to sync to Zoho.`)
      }
      setRangeSyncDone(true)
      queryClient.invalidateQueries({ queryKey: ['orders'] })
      queryClient.invalidateQueries({ queryKey: ['syncStatus'] })
    } catch (err: unknown) {
      setRangeSyncError(getErrorMessage(err))
    } finally {
      setRangeSyncLoading(false)
    }
  }

  const handleCloseTrackingUploadDialog = () => {
    if (trackingUploadMutation.isPending) {
      return
    }
    setTrackingUploadDialogOpen(false)
    setTrackingSheetUrl('')
    trackingUploadMutation.reset()
  }

  const handleViewChange = (nextView: 'self' | 'fba' | 'order_list') => {
    if (nextView === orderView) {
      return
    }
    const nextParams = new URLSearchParams(searchParams)
    nextParams.set('view', nextView)
    setSearchParams(nextParams)
    setPage(0)
    setExpandedOrderId(null)
  }

  const getErrorMessage = (error: unknown): string => {
    if (!error || typeof error !== 'object') {
      return 'Unknown error'
    }

    const errObj = error as {
      message?: string
      response?: { data?: { detail?: string } }
    }

    return errObj.response?.data?.detail || errObj.message || 'Unknown error'
  }

  const handleBulkSync = async () => {
    if (!bulkFromDate || !bulkToDate) {
      setBulkError('Please select both From and To dates before starting sync.')
      return
    }

    const startDate = new Date(`${bulkFromDate}T00:00:00`)
    const endDate = new Date(`${bulkToDate}T23:59:59.999`)

    if (Number.isNaN(startDate.getTime()) || Number.isNaN(endDate.getTime())) {
      setBulkError('Invalid date range. Please select valid dates.')
      return
    }

    if (startDate > endDate) {
      setBulkError('From date must be earlier than or equal to To date.')
      return
    }

    setBulkLoading(true)
    setBulkError(null)
    setBulkDone(false)
    setBulkProgress({ queued: 0, success: 0, failed: 0 })
    setBulkFailureDetails([])

    try {
      // Fetch all orders (cap at 2000 to avoid runaway)
      const pageSize = 500
      let skip = 0
      let eligibleIds: number[] = []

      // eslint-disable-next-line no-constant-condition
      while (true) {
        const batch = await listOrders({ skip, limit: pageSize, fulfillment_channel: fulfillmentChannel })
        const matched = batch.items
          .filter((o) => {
            if (o.unmatched_count !== 0 || !o.ordered_at) {
              return false
            }

            const orderedAt = new Date(o.ordered_at)
            if (Number.isNaN(orderedAt.getTime())) {
              return false
            }

            return orderedAt >= startDate && orderedAt <= endDate
          })
          .map((o) => o.id)
        eligibleIds = eligibleIds.concat(matched)

        if (batch.items.length < pageSize || eligibleIds.length >= 2000) {
          break
        }
        skip += pageSize
      }

      setBulkTotal(eligibleIds.length)

      if (!eligibleIds.length) {
        setBulkDone(true)
        return
      }

      let queued = 0
      let success = 0
      let failed = 0

      // Sequentially queue to avoid API burst
      for (const id of eligibleIds) {
        try {
          await forceSyncOrder(id)
          queued += 1
          success += 1
          setBulkProgress({ queued, success, failed })
        } catch (err: unknown) {
          queued += 1
          failed += 1
          setBulkProgress({ queued, success, failed })

          const detail = getErrorMessage(err)
          setBulkFailureDetails((prev) => {
            if (prev.length >= 100) {
              return prev
            }
            return [...prev, `Order #${id}: ${detail}`]
          })
        }
      }

      if (failed > 0) {
        setBulkError(`${failed} order(s) failed to queue for Zoho sync.`)
      }

      setBulkDone(true)
      await queryClient.invalidateQueries({ queryKey: ['orders'] })
      await queryClient.invalidateQueries({ queryKey: ['syncStatus'] })
    } catch (err: unknown) {
      setBulkError(getErrorMessage(err) || 'Failed to load orders for bulk sync.')
    } finally {
      setBulkLoading(false)
    }
  }

  const resetFilters = () => {
    setPlatformFilter('')
    setStatusFilter('')
    setShippingStatusFilter('')
    setItemStatusFilter('')
    setZohoSyncFilter('')
    setSourceFilter('')
    setOrderedFromFilter('')
    setOrderedToFilter('')
    setSortBy('ordered_at')
    setSortDir('desc')
    setSearchInput('')
    setPriceSearch('')
    setPriceRange('0')
    setPage(0)
  }

  const bulkPercent = bulkTotal ? Math.min(Math.round((bulkProgress.queued / bulkTotal) * 100), 100) : 0
  const invalidBulkRange = Boolean(
    bulkFromDate
      && bulkToDate
      && new Date(`${bulkFromDate}T00:00:00`) > new Date(`${bulkToDate}T23:59:59.999`),
  )
  const canStartBulkSync = Boolean(bulkFromDate && bulkToDate && !invalidBulkRange)
  const isValidRangeSync = Boolean(
    rangeSyncSince && rangeSyncUntil && new Date(rangeSyncSince) < new Date(rangeSyncUntil),
  )
  const columnCount = 10
  const activeFilterCount = [
    platformFilter !== '',
    statusFilter !== '',
    shippingStatusFilter !== '',
    itemStatusFilter !== '',
    zohoSyncFilter !== '',
    sourceFilter !== '',
    !!orderedFromFilter,
    !!orderedToFilter,
    sortBy !== 'ordered_at',
    sortDir !== 'desc',
    priceSearch !== '',
  ].filter(Boolean).length
  const hasActiveFilters = activeFilterCount > 0 || !!searchInput

  const handleShippingStatusChange = (
    orderId: number,
    shipping_status: ShippingStatus,
    e: { stopPropagation: () => void },
  ) => {
    e.stopPropagation()
    updateShippingMutation.mutate({ orderId, shipping_status })
  }

  // ── Render ───────────────────────────────────────────────────────

  return (
    <Box>
      {/* Header */}
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 3, gap: 2, flexWrap: 'wrap' }}>
        <Stack spacing={1}>
          <Typography variant="h4">Orders Management</Typography>
          <Stack direction="row" spacing={1}>
            <Button
              variant={orderView === 'self' ? 'contained' : 'outlined'}
              onClick={() => handleViewChange('self')}
            >
              Self-fulfilled Orders
            </Button>
            <Button
              variant={orderView === 'fba' ? 'contained' : 'outlined'}
              onClick={() => handleViewChange('fba')}
            >
              FBA
            </Button>
            <Button
              variant={orderView === 'order_list' ? 'contained' : 'outlined'}
              onClick={() => handleViewChange('order_list')}
            >
              Order List
            </Button>
          </Stack>
        </Stack>
        {orderView !== 'order_list' && (
        <Stack direction="row" spacing={1}>
          <Tooltip title="Refresh">
            <IconButton
              onClick={() => {
                queryClient.invalidateQueries({ queryKey: ['orders'] })
                queryClient.invalidateQueries({ queryKey: ['syncStatus'] })
              }}
            >
              <Refresh />
            </IconButton>
          </Tooltip>
          <Button
            variant="outlined"
            onClick={handleOpenSaleActionsMenu}
            endIcon={<ArrowDropDown />}
            disabled={bulkLoading || rangeSyncLoading || refreshMatchingMutation.isPending || trackingUploadMutation.isPending}
          >
            Sale Actions
          </Button>
          <Menu
            anchorEl={saleActionsAnchorEl}
            open={isSaleActionsMenuOpen}
            onClose={handleCloseSaleActionsMenu}
          >

            {hasRole(['ADMIN', 'SALES_REP']) && (
              <MenuItem
                onClick={() => {
                  handleCloseSaleActionsMenu()
                  setTrackingUploadDialogOpen(true)
                }}
              >
                Sync tracking from Google Sheet
              </MenuItem>
            )}
            {hasRole(['ADMIN', 'SALES_REP']) && (
              <MenuItem
                onClick={() => {
                  shippingStatusUploadInputRef.current?.click()
                }}
              >
                Upload Shipping Status CSV
              </MenuItem>
            )}
            {hasRole(['ADMIN']) && (
              <MenuItem
                onClick={() => {
                  handleCloseSaleActionsMenu()
                  setRangeSyncDialogOpen(true)
                  setRangeSyncError(null)
                  setRangeSyncDone(false)
                  setRangeSyncTotal(0)
                  setRangeSyncProgress({ queued: 0, syncing: 0, success: 0, failed: 0 })
                  setRangeSyncSince('')
                  setRangeSyncUntil('')
                  setRangeSyncFailureDetails([])
                }}
              >
                Range Sync
              </MenuItem>
            )}
            {hasRole(['ADMIN']) && (
              <MenuItem
                onClick={() => {
                  handleCloseSaleActionsMenu()
                  refreshMatchingMutation.mutate()
                }}
                disabled={refreshMatchingMutation.isPending}
              >
                {refreshMatchingMutation.isPending ? 'Refreshing Matching...' : 'Refresh Matching'}
              </MenuItem>
            )}
            {hasRole(['ADMIN']) && (
              <MenuItem
                onClick={() => {
                  handleCloseSaleActionsMenu()
                  setBulkDialogOpen(true)
                  setBulkError(null)
                  setBulkDone(false)
                  setBulkTotal(0)
                  setBulkProgress({ queued: 0, success: 0, failed: 0 })
                  setBulkFromDate('')
                  setBulkToDate('')
                  setBulkFailureDetails([])
                }}
              >
                Sync matched to Zoho
              </MenuItem>
            )}
          </Menu>
          {hasRole(['ADMIN', 'SALES_REP']) && (
            <>
              <input
                type="file"
                accept=".csv"
                style={{ display: 'none' }}
                ref={shippingStatusUploadInputRef}
                onChange={handleShippingStatusFileUpload}
              />
              {orderView === 'self' && <TrackingSyncButton />}
              <OrderImportButton fulfillmentChannel={fulfillmentChannel} />
            </>
          )}
        </Stack>
        )}
      </Box>

      {orderView === 'order_list' ? (
        <OrderListPanel />
      ) : (
        <>
      <OrderSummaryCards
        totalOrders={orderSummary?.totalOrders ?? ordersData?.total ?? 0}
        unmatchedOrders={orderSummary?.unmatchedOrders ?? 0}
        unmatchedItems={orderSummary?.unmatchedItems ?? 0}
      />
      {/* Search + Filters */}
      <Paper sx={{ p: 2, mb: 2 }}>
        <Stack direction={{ xs: 'column', md: 'row' }} spacing={1.5} alignItems={{ xs: 'stretch', md: 'center' }}>
          <Box sx={{ minWidth: 280, flex: 1 }}>
            <SearchField
              fullWidth
              size="small"
              placeholder="Search order ID, customer, SKU, or item name..."
              value={searchInput}
              onChange={(value) => {
                setSearchInput(value)
                setPage(0)
              }}
            />
          </Box>
          <TextField
            size="small"
            label="Price Search"
            type="number"
            value={priceSearch}
            onChange={(e) => {
              setPriceSearch(e.target.value)
              setPage(0)
            }}
            inputProps={{ min: 0, step: 0.01 }}
            sx={{ minWidth: 150 }}
          />
          <TextField
            size="small"
            label="Range +/-"
            type="number"
            value={priceRange}
            onChange={(e) => {
              setPriceRange(e.target.value)
              setPage(0)
            }}
            inputProps={{ min: 0, step: 0.01 }}
            sx={{ width: 120 }}
          />
          <Button
            variant={activeFilterCount > 0 ? 'contained' : 'outlined'}
            startIcon={<FilterList />}
            onClick={() => setFiltersDialogOpen(true)}
          >
            Filters{activeFilterCount > 0 ? ` (${activeFilterCount})` : ''}
          </Button>
          <Button size="small" onClick={resetFilters} disabled={!hasActiveFilters}>
            Clear
          </Button>
        </Stack>
        {activeFilterCount > 0 && (
          <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap sx={{ mt: 1.5, pt: 1, borderTop: '1px solid', borderColor: 'divider' }}>
            <Typography variant="caption" color="text.secondary" fontWeight={600}>
              Active:
            </Typography>
            {platformFilter && (
              <Chip
                size="small"
                label={`Platform: ${PLATFORM_LABELS[platformFilter] ?? platformFilter}`}
                onDelete={() => {
                  setPlatformFilter('')
                  setPage(0)
                }}
                color="primary"
                variant="outlined"
              />
            )}
            {shippingStatusFilter && (
              <Chip
                size="small"
                label={`Shipping: ${shippingStatusFilter.replace(/_/g, ' ')}`}
                onDelete={() => {
                  setShippingStatusFilter('')
                  setPage(0)
                }}
                color="primary"
                variant="outlined"
              />
            )}
            {statusFilter && (
              <Chip
                size="small"
                label={`Status: ${statusFilter.replace(/_/g, ' ')}`}
                onDelete={() => {
                  setStatusFilter('')
                  setPage(0)
                }}
                color="primary"
                variant="outlined"
              />
            )}
            {itemStatusFilter && (
              <Chip
                size="small"
                label={`Items: ${itemStatusFilter}`}
                onDelete={() => {
                  setItemStatusFilter('')
                  setPage(0)
                }}
                color="primary"
                variant="outlined"
              />
            )}
            {zohoSyncFilter && (
              <Chip
                size="small"
                label={`Zoho: ${zohoSyncFilter}`}
                onDelete={() => {
                  setZohoSyncFilter('')
                  setPage(0)
                }}
                color="primary"
                variant="outlined"
              />
            )}
            {(orderedFromFilter || orderedToFilter) && (
              <Chip
                size="small"
                label={`Date: ${orderedFromFilter || '...'} to ${orderedToFilter || '...'}`}
                onDelete={() => {
                  setOrderedFromFilter('')
                  setOrderedToFilter('')
                  setPage(0)
                }}
                color="primary"
                variant="outlined"
              />
            )}
            {priceSearch && (
              <Chip
                size="small"
                label={`Price: $${priceSearch} (±${priceRange})`}
                onDelete={() => {
                  setPriceSearch('')
                  setPage(0)
                }}
                color="primary"
                variant="outlined"
              />
            )}
            <Button size="small" onClick={resetFilters} sx={{ textTransform: 'none', py: 0, fontSize: '0.75rem' }}>
              Clear all
            </Button>
          </Stack>
        )}
      </Paper>

      {/* Orders Table */}
      <Paper>
        <TableContainer>
          <Table size="small">
            <TableHead>
              <TableRow sx={{ bgcolor: 'background.default' }}>
                <TableCell sx={{ width: 40 }} />

                {/* Order # */}
                <TableCell>
                  <Box
                    sx={{ display: 'inline-flex', alignItems: 'center', cursor: 'pointer', userSelect: 'none' }}
                    onClick={() => {
                      if (sortBy === 'external_order_id') {
                        setSortDir(sortDir === 'asc' ? 'desc' : 'asc')
                      } else {
                        setSortBy('external_order_id')
                        setSortDir('desc')
                      }
                      setPage(0)
                    }}
                  >
                    <Typography variant="caption" fontWeight={700} sx={{ textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                      Order #
                    </Typography>
                    {sortBy === 'external_order_id' ? (
                      sortDir === 'asc' ? <KeyboardArrowUp fontSize="small" color="primary" /> : <KeyboardArrowDown fontSize="small" color="primary" />
                    ) : (
                      <ArrowDropDown fontSize="small" sx={{ color: 'text.disabled', opacity: 0.5 }} />
                    )}
                  </Box>
                </TableCell>

                {/* Platform Filter */}
                <TableCell>
                  <Box sx={{ display: 'inline-flex', alignItems: 'center', gap: 0.5, flexWrap: 'wrap' }}>
                    <Box
                      sx={{ display: 'inline-flex', alignItems: 'center', cursor: 'pointer', userSelect: 'none' }}
                      onClick={(e) => setPlatformAnchorEl(e.currentTarget)}
                    >
                      <Typography
                        variant="caption"
                        fontWeight={700}
                        sx={{
                          textTransform: 'uppercase',
                          letterSpacing: '0.04em',
                          color: platformFilter ? 'primary.main' : 'text.primary',
                        }}
                      >
                        Platform
                      </Typography>
                      <ArrowDropDown
                        fontSize="small"
                        sx={{ color: platformFilter ? 'primary.main' : 'text.secondary' }}
                      />
                    </Box>
                    {platformFilter && (
                      <Chip
                        size="small"
                        label={PLATFORM_LABELS[platformFilter] ?? platformFilter}
                        color="primary"
                        variant="filled"
                        onDelete={(e) => {
                          e.stopPropagation()
                          setPlatformFilter('')
                          setPage(0)
                        }}
                        sx={{ height: 20, fontSize: '0.7rem', fontWeight: 600 }}
                      />
                    )}
                  </Box>
                  <Menu
                    anchorEl={platformAnchorEl}
                    open={Boolean(platformAnchorEl)}
                    onClose={() => setPlatformAnchorEl(null)}
                    slotProps={{ paper: { sx: { maxHeight: 380, minWidth: 200 } } }}
                  >
                    <MenuItem
                      selected={platformFilter === ''}
                      onClick={() => {
                        setPlatformFilter('')
                        setPage(0)
                        setPlatformAnchorEl(null)
                      }}
                    >
                      All Platforms
                    </MenuItem>
                    <Divider />
                    {(Object.keys(PLATFORM_LABELS) as OrderPlatform[]).map((p) => (
                      <MenuItem
                        key={p}
                        selected={platformFilter === p}
                        onClick={() => {
                          setPlatformFilter(p)
                          setPage(0)
                          setPlatformAnchorEl(null)
                        }}
                      >
                        {PLATFORM_LABELS[p]}
                      </MenuItem>
                    ))}
                  </Menu>
                </TableCell>

                {/* Tracking */}
                <TableCell>
                  <Typography variant="caption" fontWeight={700} sx={{ textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                    Tracking
                  </Typography>
                </TableCell>

                {/* Customer */}
                <TableCell>
                  <Typography variant="caption" fontWeight={700} sx={{ textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                    Customer
                  </Typography>
                </TableCell>

                {/* Unmatched Filter */}
                <TableCell align="center">
                  <Box sx={{ display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: 0.5, flexWrap: 'wrap' }}>
                    <Box
                      sx={{ display: 'inline-flex', alignItems: 'center', cursor: 'pointer', userSelect: 'none' }}
                      onClick={(e) => setUnmatchedAnchorEl(e.currentTarget)}
                    >
                      <Typography
                        variant="caption"
                        fontWeight={700}
                        sx={{
                          textTransform: 'uppercase',
                          letterSpacing: '0.04em',
                          color: itemStatusFilter ? 'error.main' : 'text.primary',
                        }}
                      >
                        Unmatched
                      </Typography>
                      <ArrowDropDown
                        fontSize="small"
                        sx={{ color: itemStatusFilter ? 'error.main' : 'text.secondary' }}
                      />
                    </Box>
                    {itemStatusFilter && (
                      <Chip
                        size="small"
                        label={itemStatusFilter}
                        color={itemStatusFilter === 'UNMATCHED' ? 'error' : 'default'}
                        variant="filled"
                        onDelete={(e) => {
                          e.stopPropagation()
                          setItemStatusFilter('')
                          setPage(0)
                        }}
                        sx={{ height: 20, fontSize: '0.7rem', fontWeight: 600 }}
                      />
                    )}
                  </Box>
                  <Menu
                    anchorEl={unmatchedAnchorEl}
                    open={Boolean(unmatchedAnchorEl)}
                    onClose={() => setUnmatchedAnchorEl(null)}
                  >
                    <MenuItem
                      selected={itemStatusFilter === ''}
                      onClick={() => {
                        setItemStatusFilter('')
                        setPage(0)
                        setUnmatchedAnchorEl(null)
                      }}
                    >
                      All Items
                    </MenuItem>
                    <Divider />
                    {ITEM_STATUS_OPTIONS.map((s) => (
                      <MenuItem
                        key={s}
                        selected={itemStatusFilter === s}
                        onClick={() => {
                          setItemStatusFilter(s)
                          setPage(0)
                          setUnmatchedAnchorEl(null)
                        }}
                      >
                        {s === 'UNMATCHED' ? 'UNMATCHED (Action Needed)' : s}
                      </MenuItem>
                    ))}
                  </Menu>
                </TableCell>

                {/* Platform Total Sort */}
                <TableCell align="right">
                  <Box
                    sx={{ display: 'inline-flex', alignItems: 'center', justifyContent: 'flex-end', cursor: 'pointer', userSelect: 'none' }}
                    onClick={() => {
                      if (sortBy === 'total_amount') {
                        setSortDir(sortDir === 'asc' ? 'desc' : 'asc')
                      } else {
                        setSortBy('total_amount')
                        setSortDir('desc')
                      }
                      setPage(0)
                    }}
                  >
                    <Typography
                      variant="caption"
                      fontWeight={700}
                      sx={{
                        textTransform: 'uppercase',
                        letterSpacing: '0.04em',
                        color: sortBy === 'total_amount' ? 'primary.main' : 'text.primary',
                      }}
                    >
                      Platform Total
                    </Typography>
                    {sortBy === 'total_amount' ? (
                      sortDir === 'asc' ? <KeyboardArrowUp fontSize="small" color="primary" /> : <KeyboardArrowDown fontSize="small" color="primary" />
                    ) : (
                      <ArrowDropDown fontSize="small" sx={{ color: 'text.disabled', opacity: 0.5 }} />
                    )}
                  </Box>
                </TableCell>

                {/* Shipping Status Filter */}
                <TableCell>
                  <Box sx={{ display: 'inline-flex', alignItems: 'center', gap: 0.5, flexWrap: 'wrap' }}>
                    <Box
                      sx={{ display: 'inline-flex', alignItems: 'center', cursor: 'pointer', userSelect: 'none' }}
                      onClick={(e) => setShippingStatusAnchorEl(e.currentTarget)}
                    >
                      <Typography
                        variant="caption"
                        fontWeight={700}
                        sx={{
                          textTransform: 'uppercase',
                          letterSpacing: '0.04em',
                          color: shippingStatusFilter ? 'primary.main' : 'text.primary',
                        }}
                      >
                        Shipping Status
                      </Typography>
                      <ArrowDropDown
                        fontSize="small"
                        sx={{ color: shippingStatusFilter ? 'primary.main' : 'text.secondary' }}
                      />
                    </Box>
                    {shippingStatusFilter && (
                      <Chip
                        size="small"
                        label={shippingStatusFilter.replace(/_/g, ' ')}
                        color="primary"
                        variant="filled"
                        onDelete={(e) => {
                          e.stopPropagation()
                          setShippingStatusFilter('')
                          setPage(0)
                        }}
                        sx={{ height: 20, fontSize: '0.7rem', fontWeight: 600 }}
                      />
                    )}
                  </Box>
                  <Menu
                    anchorEl={shippingStatusAnchorEl}
                    open={Boolean(shippingStatusAnchorEl)}
                    onClose={() => setShippingStatusAnchorEl(null)}
                    slotProps={{ paper: { sx: { maxHeight: 350, minWidth: 180 } } }}
                  >
                    <MenuItem
                      selected={shippingStatusFilter === ''}
                      onClick={() => {
                        setShippingStatusFilter('')
                        setPage(0)
                        setShippingStatusAnchorEl(null)
                      }}
                    >
                      All Shipping Statuses
                    </MenuItem>
                    <Divider />
                    {SHIPPING_STATUS_OPTIONS.map((s) => (
                      <MenuItem
                        key={s}
                        selected={shippingStatusFilter === s}
                        onClick={() => {
                          setShippingStatusFilter(s)
                          setPage(0)
                          setShippingStatusAnchorEl(null)
                        }}
                      >
                        {s.replace(/_/g, ' ')}
                      </MenuItem>
                    ))}
                  </Menu>
                </TableCell>

                {/* Zoho Sync Filter */}
                <TableCell>
                  <Box sx={{ display: 'inline-flex', alignItems: 'center', gap: 0.5, flexWrap: 'wrap' }}>
                    <Box
                      sx={{ display: 'inline-flex', alignItems: 'center', cursor: 'pointer', userSelect: 'none' }}
                      onClick={(e) => setZohoSyncAnchorEl(e.currentTarget)}
                    >
                      <Typography
                        variant="caption"
                        fontWeight={700}
                        sx={{
                          textTransform: 'uppercase',
                          letterSpacing: '0.04em',
                          color: zohoSyncFilter ? 'primary.main' : 'text.primary',
                        }}
                      >
                        Zoho Sync
                      </Typography>
                      <ArrowDropDown
                        fontSize="small"
                        sx={{ color: zohoSyncFilter ? 'primary.main' : 'text.secondary' }}
                      />
                    </Box>
                    {zohoSyncFilter && (
                      <Chip
                        size="small"
                        label={zohoSyncFilter}
                        color={zohoSyncFilter === 'ERROR' ? 'error' : zohoSyncFilter === 'SYNCED' ? 'success' : 'warning'}
                        variant="filled"
                        onDelete={(e) => {
                          e.stopPropagation()
                          setZohoSyncFilter('')
                          setPage(0)
                        }}
                        sx={{ height: 20, fontSize: '0.7rem', fontWeight: 600 }}
                      />
                    )}
                  </Box>
                  <Menu
                    anchorEl={zohoSyncAnchorEl}
                    open={Boolean(zohoSyncAnchorEl)}
                    onClose={() => setZohoSyncAnchorEl(null)}
                  >
                    <MenuItem
                      selected={zohoSyncFilter === ''}
                      onClick={() => {
                        setZohoSyncFilter('')
                        setPage(0)
                        setZohoSyncAnchorEl(null)
                      }}
                    >
                      All Sync Statuses
                    </MenuItem>
                    <Divider />
                    {(['PENDING', 'DIRTY', 'QUEUED', 'SYNCING', 'SYNCED', 'ERROR'] as ZohoSyncStatus[]).map((s) => (
                      <MenuItem
                        key={s}
                        selected={zohoSyncFilter === s}
                        onClick={() => {
                          setZohoSyncFilter(s)
                          setPage(0)
                          setZohoSyncAnchorEl(null)
                        }}
                      >
                        {s}
                      </MenuItem>
                    ))}
                  </Menu>
                </TableCell>

                {/* Ordered Sort & Date Filter */}
                <TableCell>
                  <Box sx={{ display: 'inline-flex', alignItems: 'center', gap: 0.5, flexWrap: 'wrap' }}>
                    <Box
                      sx={{ display: 'inline-flex', alignItems: 'center', cursor: 'pointer', userSelect: 'none' }}
                      onClick={() => {
                        if (sortBy === 'ordered_at') {
                          setSortDir(sortDir === 'asc' ? 'desc' : 'asc')
                        } else {
                          setSortBy('ordered_at')
                          setSortDir('desc')
                        }
                        setPage(0)
                      }}
                    >
                      <Typography
                        variant="caption"
                        fontWeight={700}
                        sx={{
                          textTransform: 'uppercase',
                          letterSpacing: '0.04em',
                          color: sortBy === 'ordered_at' ? 'primary.main' : 'text.primary',
                        }}
                      >
                        Ordered
                      </Typography>
                      {sortBy === 'ordered_at' ? (
                        sortDir === 'asc' ? <KeyboardArrowUp fontSize="small" color="primary" /> : <KeyboardArrowDown fontSize="small" color="primary" />
                      ) : (
                        <ArrowDropDown fontSize="small" sx={{ color: 'text.disabled', opacity: 0.5 }} />
                      )}
                    </Box>
                    <Tooltip title="Filter by date range">
                      <IconButton
                        size="small"
                        onClick={(e) => {
                          e.stopPropagation()
                          setDateAnchorEl(e.currentTarget)
                        }}
                        sx={{
                          p: 0.25,
                          color: (orderedFromFilter || orderedToFilter) ? 'primary.main' : 'text.secondary',
                        }}
                      >
                        <DateRange sx={{ fontSize: 16 }} />
                      </IconButton>
                    </Tooltip>
                    {(orderedFromFilter || orderedToFilter) && (
                      <Chip
                        size="small"
                        label={`${orderedFromFilter || '...'} to ${orderedToFilter || '...'}`}
                        color="primary"
                        variant="filled"
                        onDelete={(e) => {
                          e.stopPropagation()
                          setOrderedFromFilter('')
                          setOrderedToFilter('')
                          setPage(0)
                        }}
                        sx={{ height: 20, fontSize: '0.7rem', fontWeight: 600 }}
                      />
                    )}
                  </Box>
                  <Popover
                    anchorEl={dateAnchorEl}
                    open={Boolean(dateAnchorEl)}
                    onClose={() => setDateAnchorEl(null)}
                    anchorOrigin={{ vertical: 'bottom', horizontal: 'left' }}
                  >
                    <Box sx={{ p: 2, display: 'flex', flexDirection: 'column', gap: 1.5, minWidth: 220 }}>
                      <Typography variant="subtitle2" fontWeight={600}>
                        Filter by Order Date
                      </Typography>
                      <TextField
                        size="small"
                        type="date"
                        label="From"
                        value={orderedFromFilter}
                        onChange={(e) => {
                          setOrderedFromFilter(e.target.value)
                          setPage(0)
                        }}
                        InputLabelProps={{ shrink: true }}
                      />
                      <TextField
                        size="small"
                        type="date"
                        label="To"
                        value={orderedToFilter}
                        onChange={(e) => {
                          setOrderedToFilter(e.target.value)
                          setPage(0)
                        }}
                        InputLabelProps={{ shrink: true }}
                      />
                      <Stack direction="row" spacing={1} justifyContent="flex-end">
                        <Button
                          size="small"
                          onClick={() => {
                            setOrderedFromFilter('')
                            setOrderedToFilter('')
                            setPage(0)
                            setDateAnchorEl(null)
                          }}
                        >
                          Clear
                        </Button>
                        <Button
                          size="small"
                          variant="contained"
                          onClick={() => setDateAnchorEl(null)}
                        >
                          Done
                        </Button>
                      </Stack>
                    </Box>
                  </Popover>
                </TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {ordersLoading ? (
                <TableRow>
                  <TableCell colSpan={columnCount} align="center" sx={{ py: 4 }}>
                    <CircularProgress />
                  </TableCell>
                </TableRow>
              ) : !ordersData?.items.length ? (
                <TableRow>
                  <TableCell colSpan={columnCount} align="center" sx={{ py: 4 }}>
                    No orders found
                  </TableCell>
                </TableRow>
              ) : (
                ordersData.items.map((order: OrderBrief) => {
                  const isExpanded = expandedOrderId === order.id
                  return (
                    <Fragment key={order.id}>
                      <LongPressTableRow
                        hover
                        payload={order}
                        onLongPress={openHoldPrompt}
                        enableLongPress={hasRole(['ADMIN'])}
                        rowSx={{ cursor: 'pointer', '& > *': { borderBottom: isExpanded ? 'unset' : undefined } }}
                        onClick={() => setExpandedOrderId(isExpanded ? null : order.id)}
                      >
                        <TableCell sx={{ width: 40, px: 1 }}>
                          <IconButton size="small">
                            {isExpanded ? <KeyboardArrowUp /> : <KeyboardArrowDown />}
                          </IconButton>
                        </TableCell>
                        <TableCell>
                          <Typography variant="body2" fontWeight={500}>
                            {order.external_order_number || order.external_order_id}
                          </Typography>
                        </TableCell>
                        <TableCell>
                          <Chip
                            size="small"
                            label={PLATFORM_LABELS[order.platform] ?? order.platform}
                            variant="outlined"
                          />
                        </TableCell>
                        <TableCell>
                          <Typography variant="body2">
                            {order.tracking_number || '—'}
                          </Typography>
                        </TableCell>
                        <TableCell>
                          <Typography variant="body2">
                            {order.customer_name || '—'}
                          </Typography>
                        </TableCell>
                        <TableCell align="center">
                          {order.unmatched_count > 0 ? (
                            <Chip
                              label={order.unmatched_count}
                              size="small"
                              color="error"
                              variant="filled"
                            />
                          ) : (
                            <Chip label="0" size="small" color="success" variant="outlined" />
                          )}
                        </TableCell>
                        <TableCell align="right">
                          <Typography variant="body2">
                            {order.currency} {Number(order.platform_total_amount || order.total_amount || 0).toFixed(2)}
                          </Typography>
                        </TableCell>
                        <TableCell>
                          <FormControl size="small" fullWidth>
                            <Select
                              value={order.shipping_status}
                              size="small"
                              onClick={(e) => e.stopPropagation()}
                              onChange={(e) => handleShippingStatusChange(order.id, e.target.value as ShippingStatus, e)}
                              disabled={shippingUpdatingId === order.id}
                            >
                              {SHIPPING_STATUS_OPTIONS.map((s) => (
                                <MenuItem key={s} value={s}>
                                  {s.replace(/_/g, ' ')}
                                </MenuItem>
                              ))}
                            </Select>
                          </FormControl>
                        </TableCell>
                        <TableCell>
                          {order.zoho_sync_status === 'ERROR' && order.zoho_sync_error ? (
                            <Tooltip title={order.zoho_sync_error} arrow placement="top">
                              <span>
                                <ZohoSyncStatusChip status={order.zoho_sync_status} variant="outlined" />
                              </span>
                            </Tooltip>
                          ) : (
                            <ZohoSyncStatusChip status={order.zoho_sync_status} variant="outlined" />
                          )}
                        </TableCell>
                        <TableCell>
                          <Typography variant="body2">
                            {order.ordered_at
                              ? new Date(order.ordered_at).toLocaleDateString()
                              : '—'}
                          </Typography>
                        </TableCell>
                      </LongPressTableRow>
                      {/* Expandable items panel */}
                      <TableRow>
                        <TableCell sx={{ py: 0 }} colSpan={columnCount}>
                          <Collapse in={isExpanded} timeout="auto" unmountOnExit>
                            <OrderItemsPanel
                              orderId={order.id}
                              headerAction={
                                hasRole(['ADMIN']) ? (
                                  <Stack direction="row" spacing={1}>
                                    <Button
                                      size="small"
                                      variant="outlined"
                                      startIcon={<NoteAlt />}
                                      onClick={(e) => {
                                        e.stopPropagation()
                                        openHoldPrompt(order)
                                      }}
                                    >
                                      Edit Metadata
                                    </Button>
                                    <Button
                                      size="small"
                                      variant="outlined"
                                      startIcon={syncingOrderId === order.id ? <CircularProgress size={14} /> : <CloudSync />}
                                      disabled={syncingOrderId === order.id}
                                      onClick={(e) => handleForceSync(order.id, e)}
                                    >
                                      Zoho Sync
                                    </Button>
                                  </Stack>
                                ) : undefined
                              }
                            />
                          </Collapse>
                        </TableCell>
                      </TableRow>
                    </Fragment>
                  )
                })
              )}
            </TableBody>
          </Table>
        </TableContainer>
        <TablePaginationWithPageJump
          count={ordersData?.total ?? 0}
          page={page}
          rowsPerPage={rowsPerPage}
          rowsPerPageOptions={[10, 25, 50, 100]}
          onPageChange={(nextPage) => setPage(nextPage)}
          onRowsPerPageChange={(nextRowsPerPage) => {
            setRowsPerPage(nextRowsPerPage)
            setPage(0)
          }}
        />
      </Paper>



      <Dialog open={rangeSyncDialogOpen} onClose={rangeSyncLoading ? undefined : handleCloseRangeSyncDialog} maxWidth="sm" fullWidth>
        <DialogTitle>Admin: Zoho Sync by Date Range</DialogTitle>
        <DialogContent>
          <Box sx={{ mt: 2, display: 'flex', flexDirection: 'column', gap: 2 }}>
            <TextField
              label="Start Date & Time"
              type="datetime-local"
              value={rangeSyncSince}
              onChange={(e) => setRangeSyncSince(e.target.value)}
              disabled={rangeSyncLoading}
              InputLabelProps={{ shrink: true }}
              fullWidth
            />
            <TextField
              label="End Date & Time"
              type="datetime-local"
              value={rangeSyncUntil}
              onChange={(e) => setRangeSyncUntil(e.target.value)}
              disabled={rangeSyncLoading}
              InputLabelProps={{ shrink: true }}
              fullWidth
            />

            <Alert severity="warning" variant="outlined">
              Admin-only: fetches DIRTY orders within selected date range and pushes them to Zoho.
            </Alert>

            {rangeSyncError && (
              <Alert severity="error">
                {rangeSyncError}
              </Alert>
            )}

            {rangeSyncLoading && rangeSyncTotal > 0 && (
              <Box>
                <Typography variant="body2" gutterBottom>
                  Queued: {rangeSyncProgress.queued} · Syncing: {rangeSyncProgress.syncing} · Synced: {rangeSyncProgress.success} · Error: {rangeSyncProgress.failed}
                </Typography>
                <LinearProgress
                  variant="determinate"
                  value={Math.round(((rangeSyncProgress.success + rangeSyncProgress.failed) / rangeSyncTotal) * 100)}
                  sx={{ height: 10, borderRadius: 1 }}
                />
              </Box>
            )}

            {rangeSyncDone && (
              <Box>
                {rangeSyncTotal === 0 ? (
                  <Alert severity="info">No DIRTY orders found in the given date range.</Alert>
                ) : (
                  <Alert severity={rangeSyncError ? 'warning' : 'success'}>
                    Synced: {rangeSyncProgress.success} · Error: {rangeSyncProgress.failed} · Queued: {rangeSyncProgress.queued} · Syncing: {rangeSyncProgress.syncing}
                  </Alert>
                )}
              </Box>
            )}

            {rangeSyncFailureDetails.length > 0 && (
              <Box sx={{ mt: 2 }}>
                <Typography variant="subtitle2" color="error">
                  Failure Details (First 100):
                </Typography>
                <Box
                  sx={{
                    maxHeight: 200,
                    overflowY: 'auto',
                    border: '1px solid',
                    borderColor: 'divider',
                    p: 1,
                    borderRadius: 1,
                    bgcolor: 'background.paper',
                    fontSize: '0.875rem',
                  }}
                >
                  {rangeSyncFailureDetails.map((msg, i) => (
                    <Box key={i} sx={{ mb: 0.5 }}>
                      {msg}
                    </Box>
                  ))}
                </Box>
              </Box>
            )}
          </Box>
        </DialogContent>
        <DialogActions>
          <Button onClick={handleCloseRangeSyncDialog} disabled={rangeSyncLoading}>
            {rangeSyncDone ? 'Close' : 'Cancel'}
          </Button>
          {!rangeSyncDone && (
            <Button
              variant="contained"
              onClick={handleRangeSync}
              disabled={rangeSyncLoading || !rangeSyncSince || !rangeSyncUntil}
              startIcon={rangeSyncLoading ? <CircularProgress size={18} /> : <DateRange />}
            >
              {rangeSyncLoading ? 'Syncing...' : 'Start Range Sync'}
            </Button>
          )}
        </DialogActions>
      </Dialog>

      <Dialog open={trackingUploadDialogOpen} onClose={handleCloseTrackingUploadDialog} maxWidth="sm" fullWidth>
        <DialogTitle>Sync Tracking from Google Sheet</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            <Typography variant="body2" color="text.secondary">
              Paste the Google Sheets URL to automatically sync and match tracking numbers for standard orders (FBA orders will be ignored).
            </Typography>
            <TextField
              fullWidth
              label="Google Sheets URL"
              variant="outlined"
              placeholder="https://docs.google.com/spreadsheets/d/..."
              value={trackingSheetUrl}
              onChange={(e) => setTrackingSheetUrl(e.target.value)}
              disabled={trackingUploadMutation.isPending}
            />
            {trackingUploadMutation.isError && (
              <Alert severity="error">
                {(
                  trackingUploadMutation.error as { response?: { data?: { detail?: string } }; message?: string }
                ).response?.data?.detail
                  || (trackingUploadMutation.error as Error)?.message
                  || 'Tracking sync failed.'}
              </Alert>
            )}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={handleCloseTrackingUploadDialog} disabled={trackingUploadMutation.isPending}>
            Cancel
          </Button>
          <Button
            onClick={() => trackingUploadMutation.mutate()}
            variant="contained"
            disabled={!trackingSheetUrl.trim() || trackingUploadMutation.isPending}
            startIcon={trackingUploadMutation.isPending ? <CircularProgress size={18} /> : <Sync />}
          >
            {trackingUploadMutation.isPending ? 'Syncing...' : 'Sync'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Bulk Zoho sync dialog */}
      <Dialog
        open={bulkDialogOpen}
        onClose={bulkLoading ? undefined : () => setBulkDialogOpen(false)}
        fullWidth
        maxWidth="sm"
      >
        <DialogTitle>Sync matched orders to Zoho</DialogTitle>
        <DialogContent dividers>
          <Stack spacing={2}>
            <Typography variant="body2" color="text.secondary">
              Select a date range first. Only matched orders within that range are queued to Zoho,
              up to 2000 orders, sequentially to avoid API spikes.
            </Typography>
            <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
              <TextField
                type="date"
                label="From"
                value={bulkFromDate}
                onChange={(e) => setBulkFromDate(e.target.value)}
                fullWidth
                InputLabelProps={{ shrink: true }}
                disabled={bulkLoading}
              />
              <TextField
                type="date"
                label="To"
                value={bulkToDate}
                onChange={(e) => setBulkToDate(e.target.value)}
                fullWidth
                InputLabelProps={{ shrink: true }}
                disabled={bulkLoading}
              />
            </Stack>
            {invalidBulkRange && (
              <Alert severity="warning">
                From date must be earlier than or equal to To date.
              </Alert>
            )}
            <Stack spacing={1}>
              <Typography variant="body2">
                Eligible orders: {bulkTotal}
              </Typography>
              <Typography variant="body2">
                Success: {bulkProgress.success} · Failed: {bulkProgress.failed}
              </Typography>
              <LinearProgress
                variant={bulkTotal ? 'determinate' : 'indeterminate'}
                value={bulkTotal ? bulkPercent : undefined}
              />
              {bulkTotal > 0 && (
                <Typography variant="caption" color="text.secondary">
                  {bulkPercent}%
                </Typography>
              )}
            </Stack>
            {bulkLoading && (
              <Alert severity="info" icon={<CircularProgress size={16} />}>
                Queueing matched orders to Zoho...
              </Alert>
            )}
            {bulkDone && !bulkLoading && !bulkError && bulkTotal > 0 && (
              <Alert severity="success">All matched orders queued successfully.</Alert>
            )}
            {bulkDone && !bulkLoading && bulkTotal === 0 && (
              <Alert severity="info">No matched orders found to sync.</Alert>
            )}
            {bulkError && (
              <Alert severity="warning" sx={{ whiteSpace: 'pre-line' }}>
                {bulkError}
              </Alert>
            )}
            {bulkFailureDetails.length > 0 && (
              <Alert severity="error" sx={{ maxHeight: 220, overflowY: 'auto' }}>
                <Typography variant="subtitle2" sx={{ mb: 0.5 }}>
                  Sync errors
                </Typography>
                {bulkFailureDetails.map((detail) => (
                  <Typography key={detail} variant="body2">
                    {detail}
                  </Typography>
                ))}
              </Alert>
            )}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setBulkDialogOpen(false)} disabled={bulkLoading}>
            Close
          </Button>
          <Button onClick={handleBulkSync} variant="contained" disabled={bulkLoading || !canStartBulkSync}>
            {bulkLoading ? 'Syncing…' : 'Start sync'}
          </Button>
        </DialogActions>
      </Dialog>

      <Dialog open={filtersDialogOpen} onClose={() => setFiltersDialogOpen(false)} fullWidth maxWidth="sm">
        <DialogTitle>Order Filters</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            <FormControl size="small" fullWidth>
              <InputLabel>Sort By</InputLabel>
              <Select
                value={sortBy}
                onChange={(e) => {
                  setSortBy(e.target.value as (typeof SORT_BY_OPTIONS)[number]['value'])
                  setPage(0)
                }}
                label="Sort By"
              >
                {SORT_BY_OPTIONS.map((opt) => (
                  <MenuItem key={opt.value} value={opt.value}>
                    {opt.label}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
            <FormControl size="small" fullWidth>
              <InputLabel>Sort Direction</InputLabel>
              <Select
                value={sortDir}
                onChange={(e) => {
                  setSortDir(e.target.value as 'asc' | 'desc')
                  setPage(0)
                }}
                label="Sort Direction"
              >
                <MenuItem value="desc">Newest first</MenuItem>
                <MenuItem value="asc">Oldest first</MenuItem>
              </Select>
            </FormControl>
            <FormControl size="small" fullWidth>
              <InputLabel>Platform</InputLabel>
              <Select
                value={platformFilter}
                onChange={(e) => {
                  setPlatformFilter(e.target.value as OrderPlatform | '')
                  setPage(0)
                }}
                label="Platform"
              >
                <MenuItem value="">All</MenuItem>
                {(Object.keys(PLATFORM_LABELS) as OrderPlatform[]).map((p) => (
                  <MenuItem key={p} value={p}>
                    {PLATFORM_LABELS[p]}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
            <FormControl size="small" fullWidth>
              <InputLabel>Order Status</InputLabel>
              <Select
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value as OrderStatus | '')
                  setPage(0)
                }}
                label="Order Status"
              >
                <MenuItem value="">All</MenuItem>
                {ORDER_STATUS_OPTIONS.map((s) => (
                  <MenuItem key={s} value={s}>
                    {s.replace(/_/g, ' ')}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
            <FormControl size="small" fullWidth>
              <InputLabel>Shipping Status</InputLabel>
              <Select
                value={shippingStatusFilter}
                onChange={(e) => {
                  setShippingStatusFilter(e.target.value as ShippingStatus | '')
                  setPage(0)
                }}
                label="Shipping Status"
              >
                <MenuItem value="">All</MenuItem>
                {SHIPPING_STATUS_OPTIONS.map((s) => (
                  <MenuItem key={s} value={s}>
                    {s.replace(/_/g, ' ')}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
            <FormControl size="small" fullWidth>
              <InputLabel>Item Status</InputLabel>
              <Select
                value={itemStatusFilter}
                onChange={(e) => {
                  setItemStatusFilter(e.target.value as OrderItemStatus | '')
                  setPage(0)
                }}
                label="Item Status"
              >
                <MenuItem value="">All</MenuItem>
                {ITEM_STATUS_OPTIONS.map((s) => (
                  <MenuItem key={s} value={s}>
                    {s}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
            <FormControl size="small" fullWidth>
              <InputLabel>Zoho Sync</InputLabel>
              <Select
                value={zohoSyncFilter}
                onChange={(e) => {
                  setZohoSyncFilter(e.target.value as ZohoSyncStatus | '')
                  setPage(0)
                }}
                label="Zoho Sync"
              >
                <MenuItem value="">All</MenuItem>
                <MenuItem value="PENDING">PENDING</MenuItem>
                <MenuItem value="DIRTY">DIRTY</MenuItem>
                <MenuItem value="QUEUED">QUEUED</MenuItem>
                <MenuItem value="SYNCING">SYNCING</MenuItem>
                <MenuItem value="SYNCED">SYNCED</MenuItem>
                <MenuItem value="ERROR">ERROR</MenuItem>
              </Select>
            </FormControl>
            <TextField
              fullWidth
              size="small"
              label="Source"
              placeholder="e.g. EBAY_USAV_API"
              value={sourceFilter}
              onChange={(e) => {
                setSourceFilter(e.target.value)
                setPage(0)
              }}
            />
            <TextField
              fullWidth
              size="small"
              type="date"
              label="Ordered From"
              value={orderedFromFilter}
              onChange={(e) => {
                setOrderedFromFilter(e.target.value)
                setPage(0)
              }}
              InputLabelProps={{ shrink: true }}
            />
            <TextField
              fullWidth
              size="small"
              type="date"
              label="Ordered To"
              value={orderedToFilter}
              onChange={(e) => {
                setOrderedToFilter(e.target.value)
                setPage(0)
              }}
              InputLabelProps={{ shrink: true }}
            />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setFiltersDialogOpen(false)}>Close</Button>
        </DialogActions>
      </Dialog>

      {/* Force-sync feedback */}
      <Snackbar
        open={snackbarOpen}
        autoHideDuration={4000}
        onClose={() => setSnackbarOpen(false)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
      >
        <Alert
          onClose={() => setSnackbarOpen(false)}
          severity={snackbarSeverity}
          variant="filled"
          sx={{ width: '100%' }}
        >
          {snackbarMessage}
        </Alert>
      </Snackbar>

      <HoldActionPromptDialog
        open={holdPromptOpen}
        onClose={() => {
          setHoldPromptOpen(false)
          setSelectedOrder(null)
        }}
        title="Edit Order"
        onSave={() => saveHoldOrderMutation.mutate()}
        onDelete={() => deleteOrderMutation.mutate()}
        saveDisabled={!selectedOrder}
        deleteDisabled={!selectedOrder || !hasRole(['ADMIN'])}
        saveLoading={saveHoldOrderMutation.isPending}
        deleteLoading={deleteOrderMutation.isPending}
        deleteConfirmTitle="Delete Order"
        deleteConfirmMessage={
          <Typography>
            Delete order <strong>{selectedOrder?.external_order_number || selectedOrder?.external_order_id}</strong>? This action cannot be undone.
          </Typography>
        }
      >
        <Stack spacing={2} sx={{ mt: 1 }}>
          <TextField
            label="Order"
            value={selectedOrder ? selectedOrder.external_order_number || selectedOrder.external_order_id : ''}
            fullWidth
            disabled
          />
          <TextField
            label="Customer"
            value={selectedOrder?.customer_name || ''}
            fullWidth
            disabled
          />
          <FormControl fullWidth size="small">
            <InputLabel>Order Status</InputLabel>
            <Select
              value={editOrderStatus}
              onChange={(e) => setEditOrderStatus(e.target.value as OrderStatus)}
              label="Order Status"
            >
              {ORDER_STATUS_OPTIONS.map((s) => (
                <MenuItem key={s} value={s}>
                  {s.replace(/_/g, ' ')}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
          <FormControl fullWidth size="small">
            <InputLabel>Shipping Status</InputLabel>
            <Select
              value={editShippingStatus}
              onChange={(e) => setEditShippingStatus(e.target.value as ShippingStatus)}
              label="Shipping Status"
            >
              {SHIPPING_STATUS_OPTIONS.map((s) => (
                <MenuItem key={s} value={s}>
                  {s.replace(/_/g, ' ')}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
          <TextField
            label="Tracking Number"
            value={editTrackingNumber}
            onChange={(e) => setEditTrackingNumber(e.target.value)}
            fullWidth
            size="small"
          />
          <TextField
            label="Processing Notes"
            value={editNotes}
            onChange={(e) => setEditNotes(e.target.value)}
            multiline
            minRows={3}
            fullWidth
          />
        </Stack>
      </HoldActionPromptDialog>
        </>
      )}
    </Box>
  )
}
