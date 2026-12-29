/**
 * OrderItemsPanel – Inline expandable panel showing order line items.
 *
 * Renders inside a collapsed table row. For each item shows name, SKU,
 * quantity, price, status, linked variant SKU, and action buttons.
 *
 * Match action uses an Autocomplete that searches variants by product
 * name or SKU via GET /variants/search?q=...
 */
import { useState, type MouseEvent, type ReactNode } from 'react'
import {
  Box,
  Typography,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  IconButton,
  Tooltip,
  CircularProgress,
  Alert,
  Chip,
  Stack,
  Button,
  TextField,
} from '@mui/material'
import {
  LinkOff,
  Link as LinkIcon,
  CheckCircle,
  Add,
  NoteAlt,
  Visibility,
} from '@mui/icons-material'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  addOrderItem,
  deleteOrderItem,
  getOrder,
  matchItem,
  confirmItem,
  rejectItem,
  updateOrderItem,
} from '../../api/orders'
import VariantSearchAutocomplete from '../common/VariantSearchAutocomplete'
import StatusBadge from './StatusBadge'
import LongPressTableRow from '../common/LongPressTableRow'
import HoldActionPromptDialog from '../common/HoldActionPromptDialog'
import type {
  OrderDetail,
  OrderItemDetail,
  VariantSearchResult,
} from '../../types/orders'

// ── Props ────────────────────────────────────────────────────────────

interface OrderItemsPanelProps {
  orderId: number
  headerAction?: ReactNode
}

export default function OrderItemsPanel({ orderId, headerAction }: OrderItemsPanelProps) {
  const queryClient = useQueryClient()
  const [showAddItem, setShowAddItem] = useState(false)

  const { data: order, isLoading, error } = useQuery<OrderDetail>({
    queryKey: ['order', orderId],
    queryFn: () => getOrder(orderId),
  })

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['order', orderId] })
    queryClient.invalidateQueries({ queryKey: ['orders'] })
    queryClient.invalidateQueries({ queryKey: ['syncStatus'] })
  }

  if (isLoading) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', py: 3 }}>
        <CircularProgress size={24} />
      </Box>
    )
  }

  if (error) {
    return (
      <Alert severity="error" sx={{ m: 2 }}>
        Failed to load order items.
      </Alert>
    )
  }

  if (!order) {
    return (
      <Typography variant="body2" color="text.secondary" sx={{ py: 2, px: 2 }}>
        No line items.
      </Typography>
    )
  }

  return (
    <Box sx={{ p: 1.5, bgcolor: 'action.hover' }}>
      <Stack
        direction="row"
        spacing={2}
        useFlexGap
        alignItems="center"
        sx={{ mb: 1.25, flexWrap: 'wrap' }}
      >
        <Box sx={{ minWidth: 140, maxWidth: 220, flexShrink: 1, overflow: 'hidden' }}>
          <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>
            Customer
          </Typography>
          <Typography variant="body2" sx={{ fontSize: '0.82rem', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
            {order.customer_name || 'No customer'}
          </Typography>
        </Box>
        <Box sx={{ minWidth: 180, maxWidth: 300, flexShrink: 1, overflow: 'hidden' }}>
          <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>
            Email
          </Typography>
          <Typography variant="body2" sx={{ fontSize: '0.82rem', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
            {order.customer_email || '-'}
          </Typography>
        </Box>
        <Box sx={{ minWidth: 120, maxWidth: 180, flexShrink: 0 }}>
          <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>
            External ID
          </Typography>
          <Typography variant="body2" sx={{ fontSize: '0.82rem' }}>
            {order.external_order_number || order.external_order_id}
          </Typography>
        </Box>
        <Box sx={{ minWidth: 68, flexShrink: 0 }}>
          <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>
            Items
          </Typography>
          <Typography variant="body2" sx={{ fontSize: '0.82rem' }}>
            {order.items.length}
          </Typography>
        </Box>
        <Box sx={{ minWidth: 120, maxWidth: 190, flexShrink: 1, overflow: 'hidden' }}>
          <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>
            Source
          </Typography>
          <Typography variant="body2" sx={{ fontSize: '0.82rem', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
            {order.source || '—'}
          </Typography>
        </Box>
        {(order.platform === 'ECWID' || order.platform === 'SHOPIFY') && (
          <Box sx={{ minWidth: 68, flexShrink: 0 }}>
            <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>
              Tax
            </Typography>
            <Typography variant="body2" sx={{ fontSize: '0.82rem' }}>
              {Number(order.tax_amount || 0).toFixed(2)}
            </Typography>
          </Box>
        )}
        <Box sx={{ minWidth: 110, flexShrink: 0 }}>
          <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>
            Shipping Charge
          </Typography>
          <Typography variant="body2" sx={{ fontSize: '0.82rem' }}>
            {Number(order.shipping_amount || 0).toFixed(2)}
          </Typography>
        </Box>
        <Box sx={{ minWidth: 120, flexShrink: 0 }}>
          <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>
            Zoho Total
          </Typography>
          <Typography variant="body2" sx={{ fontSize: '0.82rem' }}>
            {order.currency} {Number(order.zoho_total_amount || 0).toFixed(2)}
          </Typography>
        </Box>
        <Box sx={{ minWidth: 220, maxWidth: 360, flexShrink: 1, overflow: 'hidden' }}>
          <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>
            Shipping Address
          </Typography>
          <Typography variant="body2" sx={{ fontSize: '0.82rem', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
            {[
              order.shipping_address_line1,
              order.shipping_address_line2,
              order.shipping_city,
              order.shipping_state,
              order.shipping_postal_code,
              order.shipping_country,
            ]
              .filter(Boolean)
              .join(', ') || '—'}
          </Typography>
        </Box>
      </Stack>
      <Stack
        direction="row"
        spacing={2}
        useFlexGap
        alignItems="center"
        flexWrap="wrap"
        sx={{ mb: 1 }}
      >
        <Typography variant="subtitle2">
          Line Items
        </Typography>
        {headerAction && (
          <Box>
            {headerAction}
          </Box>
        )}
      </Stack>
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell>Item Name</TableCell>
            <TableCell>Ext SKU</TableCell>
            <TableCell align="center">Qty</TableCell>
            <TableCell align="right">Unit</TableCell>
            <TableCell align="right">Total</TableCell>
            <TableCell align="center">Status</TableCell>
            <TableCell>Variant SKU</TableCell>
            <TableCell align="center">Actions</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {!order.items.length && (
            <TableRow>
              <TableCell colSpan={8} align="center">
                <Typography variant="body2" color="text.secondary">
                  No line items.
                </Typography>
              </TableCell>
            </TableRow>
          )}
          {order.items.map((item: OrderItemDetail) => (
            <ItemRow key={item.id} item={item} platform={order.platform} onAction={invalidate} />
          ))}
          <TableRow>
            <TableCell colSpan={8}>
              <Button
                size="small"
                variant="outlined"
                startIcon={<Add />}
                onClick={() => setShowAddItem((current) => !current)}
              >
                {showAddItem ? 'Hide Add Item' : 'Add New Item'}
              </Button>
            </TableCell>
          </TableRow>
          {showAddItem && (
            <AddOrderItemRow
              orderId={orderId}
              onChanged={invalidate}
              onDone={() => setShowAddItem(false)}
            />
          )}
          <TableRow>
            <TableCell colSpan={3} />
            <TableCell align="right" sx={{ fontWeight: 600 }}>
              Line Total
            </TableCell>
            <TableCell align="right" sx={{ fontWeight: 600 }}>
              {order.items
                .reduce((sum, item) => sum + Number(item.total_price || 0), 0)
                .toFixed(2)}
            </TableCell>
            <TableCell colSpan={3} />
          </TableRow>
        </TableBody>
      </Table>
    </Box>
  )
}

function AddOrderItemRow({ orderId, onChanged, onDone }: { orderId: number; onChanged: () => void; onDone: () => void }) {
  const [externalItemId, setExternalItemId] = useState('')
  const [externalSku, setExternalSku] = useState('')
  const [itemName, setItemName] = useState('')
  const [quantity, setQuantity] = useState('1')
  const [unitPrice, setUnitPrice] = useState('0')
  const [selectedVariant, setSelectedVariant] = useState<VariantSearchResult | null>(null)

  const parsedQuantity = Number(quantity) || 0
  const parsedUnitPrice = Number(unitPrice) || 0
  const computedTotal = Math.max(parsedQuantity, 0) * Math.max(parsedUnitPrice, 0)

  const addItemMutation = useMutation({
    mutationFn: () =>
      addOrderItem(orderId, {
        external_item_id: externalItemId.trim() || undefined,
        external_sku: externalSku.trim() || undefined,
        item_name: itemName.trim(),
        quantity: parsedQuantity,
        unit_price: parsedUnitPrice,
        total_price: computedTotal,
        variant_id: selectedVariant?.id,
      }),
    onSuccess: () => {
      setExternalItemId('')
      setExternalSku('')
      setItemName('')
      setQuantity('1')
      setUnitPrice('0')
      setSelectedVariant(null)
      onChanged()
      onDone()
    },
  })

  const createDisabled =
    addItemMutation.isPending || !itemName.trim() || parsedQuantity <= 0 || parsedUnitPrice < 0

  return (
    <>
      <TableRow sx={{ backgroundColor: 'background.paper' }}>
        <TableCell>
          <TextField
            size="small"
            value={itemName}
            onChange={(e) => setItemName(e.target.value)}
            placeholder="New line item name"
            fullWidth
            required
          />
        </TableCell>
        <TableCell>
          <TextField
            size="small"
            value={externalSku}
            onChange={(e) => setExternalSku(e.target.value)}
            placeholder="External SKU (optional)"
            fullWidth
          />
        </TableCell>
        <TableCell align="center">
          <TextField
            size="small"
            type="number"
            value={quantity}
            onChange={(e) => setQuantity(e.target.value)}
            inputProps={{ min: 1, step: 1 }}
            sx={{ width: 90 }}
          />
        </TableCell>
        <TableCell align="right">
          <TextField
            size="small"
            type="number"
            value={unitPrice}
            onChange={(e) => setUnitPrice(e.target.value)}
            inputProps={{ min: 0, step: 0.01 }}
            sx={{ width: 110 }}
          />
        </TableCell>
        <TableCell align="right">
          {computedTotal.toFixed(2)}
        </TableCell>
        <TableCell align="center">
          <Chip size="small" color={selectedVariant ? 'info' : 'error'} label={selectedVariant ? 'MATCHED' : 'UNMATCHED'} />
        </TableCell>
        <TableCell>
          {selectedVariant?.full_sku || '—'}
        </TableCell>
        <TableCell align="center">
          <Stack direction="row" spacing={1} justifyContent="center">
            <Button
              size="small"
              variant="contained"
              onClick={() => addItemMutation.mutate()}
              disabled={createDisabled}
            >
              {addItemMutation.isPending ? 'Adding...' : 'Add Line'}
            </Button>
            <Button size="small" onClick={onDone} disabled={addItemMutation.isPending}>
              Cancel
            </Button>
          </Stack>
        </TableCell>
      </TableRow>
      <TableRow sx={{ backgroundColor: 'background.paper' }}>
        <TableCell colSpan={8}>
          <Stack direction={{ xs: 'column', md: 'row' }} spacing={1.5} alignItems={{ xs: 'stretch', md: 'center' }}>
            <VariantSearchAutocomplete value={selectedVariant} onChange={setSelectedVariant} />
            <TextField
              size="small"
              label="External Item ID"
              value={externalItemId}
              onChange={(e) => setExternalItemId(e.target.value)}
              placeholder="Optional"
              sx={{ minWidth: { xs: '100%', md: 260 } }}
            />
          </Stack>
          {addItemMutation.isError && (
            <Alert severity="error" sx={{ mt: 1 }}>
              {(addItemMutation.error as { response?: { data?: { detail?: string } }; message?: string })?.response?.data?.detail
                || (addItemMutation.error as { message?: string })?.message
                || 'Failed to create line item.'}
            </Alert>
          )}
        </TableCell>
      </TableRow>
    </>
  )
}

// ── Item Row with actions ────────────────────────────────────────────

function ItemRow({ item, platform, onAction }: { item: OrderItemDetail; platform: string; onAction: () => void }) {
  const [selectedVariant, setSelectedVariant] = useState<VariantSearchResult | null>(null)
  const [showMatch, setShowMatch] = useState(false)
  const [promptOpen, setPromptOpen] = useState(false)
  const [externalItemId, setExternalItemId] = useState(item.external_item_id || '')
  const [externalSku, setExternalSku] = useState(item.external_sku || '')
  const [itemName, setItemName] = useState(item.item_name)
  const [quantity, setQuantity] = useState(String(item.quantity))
  const [unitPrice, setUnitPrice] = useState(String(item.unit_price))

  const parsedQuantity = Number(quantity) || 0
  const parsedUnitPrice = Number(unitPrice) || 0
  const computedTotalPrice = Math.max(parsedQuantity, 0) * Math.max(parsedUnitPrice, 0)

  const matchMutation = useMutation({
    mutationFn: () =>
      matchItem(item.id, {
        variant_id: selectedVariant!.id,
      }),
    onSuccess: () => {
      setShowMatch(false)
      setSelectedVariant(null)
      onAction()
    },
  })

  const confirmMutation = useMutation({
    mutationFn: () => confirmItem(item.id),
    onSuccess: onAction,
  })

  const rejectMutation = useMutation({
    mutationFn: () => rejectItem(item.id),
    onSuccess: onAction,
  })

  const saveMutation = useMutation({
    mutationFn: () =>
      updateOrderItem(item.id, {
        external_item_id: externalItemId.trim() || null,
        external_sku: externalSku.trim() || null,
        item_name: itemName.trim(),
        quantity: parsedQuantity,
        unit_price: parsedUnitPrice,
        total_price: computedTotalPrice,
        variant_id: selectedVariant ? selectedVariant.id : item.variant_id ?? undefined,
      }),
    onSuccess: async () => {
      setPromptOpen(false)
      await onAction()
    },
  })

  const deleteMutation = useMutation({
    mutationFn: () => deleteOrderItem(item.id),
    onSuccess: async () => {
      setPromptOpen(false)
      await onAction()
    },
  })

  const anyPending =
    matchMutation.isPending
    || confirmMutation.isPending
    || rejectMutation.isPending
    || saveMutation.isPending
    || deleteMutation.isPending

  const openPrompt = () => {
    setExternalItemId(item.external_item_id || '')
    setExternalSku(item.external_sku || '')
    setItemName(item.item_name)
    setQuantity(String(item.quantity))
    setUnitPrice(String(item.unit_price))
    setSelectedVariant(null)
    setPromptOpen(true)
  }

  let itemLink = null
  if (platform === 'AMAZON') {
    let finalAsin = item.external_asin?.trim()
    if (!finalAsin && item.external_sku && !item.external_sku.includes('-')) {
      finalAsin = item.external_sku.trim()
    }
    if (finalAsin) {
      itemLink = `https://amazon.com/dp/${finalAsin}`
    }
  } else if (platform.startsWith('EBAY_') && item.external_item_id) {
    itemLink = `https://www.ebay.com/itm/${item.external_item_id.trim()}`
  }

  return (
    <>
      <LongPressTableRow
        payload={item}
        onLongPress={openPrompt}
        longPressDelayMs={900}
        rowSx={{ cursor: 'pointer' }}
        onClick={openPrompt}
      >
        <TableCell>
          <Typography
            variant="body2"
            sx={{ maxWidth: 280, whiteSpace: 'normal', overflowWrap: 'anywhere', wordBreak: 'break-word' }}
          >
            {item.item_name}
          </Typography>
          {item.external_asin && (
            <Typography variant="caption" color="text.secondary">
              ASIN: {item.external_asin}
            </Typography>
          )}
        </TableCell>
        <TableCell>
          <Typography variant="body2">{item.external_sku || '—'}</Typography>
        </TableCell>
        <TableCell align="center">{item.quantity}</TableCell>
        <TableCell align="right">{parseFloat(item.unit_price).toFixed(2)}</TableCell>
        <TableCell align="right">{parseFloat(item.total_price).toFixed(2)}</TableCell>
        <TableCell align="center">
          <StatusBadge status={item.status} itemLevel />
        </TableCell>
        <TableCell>
          {item.variant_sku ? (
            <Chip label={item.variant_sku} size="small" variant="outlined" color="primary" />
          ) : item.variant_id ? (
            <Chip label={`V#${item.variant_id}`} size="small" variant="outlined" />
          ) : (
            '—'
          )}
        </TableCell>
        <TableCell align="center">
          <Stack direction="row" spacing={0.5} justifyContent="center">
            {itemLink && (
              <Tooltip title="View on platform">
                <IconButton
                  size="small"
                  color="info"
                  href={itemLink}
                  target="_blank"
                  rel="noopener noreferrer"
                  onClick={(e) => e.stopPropagation()}
                >
                  <Visibility fontSize="small" />
                </IconButton>
              </Tooltip>
            )}
            {item.status === 'UNMATCHED' && (
              <Tooltip title="Match to variant">
                <IconButton
                  size="small"
                  color="primary"
                  onClick={(e: MouseEvent) => {
                    e.stopPropagation()
                    setShowMatch(!showMatch)
                  }}
                  disabled={anyPending}
                >
                  <LinkIcon fontSize="small" />
                </IconButton>
              </Tooltip>
            )}
            <Tooltip title="Edit line item">
              <IconButton
                size="small"
                color="primary"
                onClick={(e: MouseEvent) => {
                  e.stopPropagation()
                  openPrompt()
                }}
                disabled={anyPending}
              >
                <NoteAlt fontSize="small" />
              </IconButton>
            </Tooltip>
            {item.status === 'MATCHED' && (
              <>
                <Tooltip title="Confirm match">
                  <IconButton
                    size="small"
                    color="success"
                    onClick={(e: MouseEvent) => {
                      e.stopPropagation()
                      confirmMutation.mutate()
                    }}
                    disabled={anyPending}
                  >
                    <CheckCircle fontSize="small" />
                  </IconButton>
                </Tooltip>
                <Tooltip title="Reject match">
                  <IconButton
                    size="small"
                    color="error"
                    onClick={(e: MouseEvent) => {
                      e.stopPropagation()
                      rejectMutation.mutate()
                    }}
                    disabled={anyPending}
                  >
                    <LinkOff fontSize="small" />
                  </IconButton>
                </Tooltip>
              </>
            )}
          </Stack>
        </TableCell>
      </LongPressTableRow>

      {/* Inline match form with variant search */}
      {showMatch && (
        <TableRow>
          <TableCell colSpan={8} sx={{ py: 1, backgroundColor: 'background.paper' }}>
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5, pl: 1 }}>
              <VariantSearchAutocomplete value={selectedVariant} onChange={setSelectedVariant} />
              <Button
                size="small"
                variant="contained"
                onClick={() => matchMutation.mutate()}
                disabled={!selectedVariant || matchMutation.isPending}
                startIcon={
                  matchMutation.isPending ? <CircularProgress size={14} /> : <LinkIcon />
                }
              >
                Match
              </Button>
              <Button size="small" onClick={() => setShowMatch(false)}>
                Cancel
              </Button>
              {matchMutation.isError && (
                <Alert severity="error" variant="outlined" sx={{ py: 0, ml: 1 }}>
                  {(matchMutation.error as Error)?.message || 'Match failed'}
                </Alert>
              )}
            </Box>
          </TableCell>
        </TableRow>
      )}

      {/* Matching notes */}
      {item.matching_notes && (
        <TableRow>
          <TableCell colSpan={8} sx={{ py: 0.5, borderBottom: 'none' }}>
            <Typography variant="caption" color="text.secondary" sx={{ pl: 1 }}>
              Note: {item.matching_notes}
            </Typography>
          </TableCell>
        </TableRow>
      )}

      <HoldActionPromptDialog
        open={promptOpen}
        onClose={() => setPromptOpen(false)}
        title="Edit Sales Order Item"
        onSave={() => saveMutation.mutate()}
        onDelete={() => deleteMutation.mutate()}
        saveDisabled={!itemName.trim() || Number(quantity) <= 0}
        deleteDisabled={false}
        saveLoading={saveMutation.isPending}
        deleteLoading={deleteMutation.isPending}
        deleteConfirmTitle="Delete Sales Order Item"
        deleteConfirmMessage={(
          <Typography>
            Delete item <strong>{item.item_name}</strong>? This action cannot be undone.
          </Typography>
        )}
      >
        <Stack spacing={2} sx={{ mt: 1 }}>
          <TextField
            label="Item ID"
            value={externalItemId}
            onChange={(e) => setExternalItemId(e.target.value)}
            fullWidth
          />
          <TextField
            label="External SKU"
            value={externalSku}
            onChange={(e) => setExternalSku(e.target.value)}
            fullWidth
          />
          <TextField
            label="Item Name"
            value={itemName}
            onChange={(e) => setItemName(e.target.value)}
            fullWidth
          />
          <TextField
            label="Quantity"
            type="number"
            value={quantity}
            onChange={(e) => setQuantity(e.target.value)}
            fullWidth
          />
          <TextField
            label="Unit Price"
            type="number"
            value={unitPrice}
            onChange={(e) => setUnitPrice(e.target.value)}
            inputProps={{ min: 0, step: 0.001 }}
            fullWidth
          />
          <TextField
            label="Total Price (Auto)"
            type="number"
            value={computedTotalPrice.toFixed(2)}
            InputProps={{ readOnly: true }}
            fullWidth
          />
          <VariantSearchAutocomplete value={selectedVariant} onChange={setSelectedVariant} />
          <Typography variant="caption" color="text.secondary">
            Current SKU: {item.variant_sku || 'Unmatched'}
          </Typography>
          {saveMutation.isError && (
            <Alert severity="error">
              {(saveMutation.error as { response?: { data?: { detail?: string } }; message?: string })?.response?.data?.detail
                || (saveMutation.error as { message?: string })?.message
                || 'Failed to update line item.'}
            </Alert>
          )}
          {deleteMutation.isError && (
            <Alert severity="error">
              {(deleteMutation.error as { response?: { data?: { detail?: string } }; message?: string })?.response?.data?.detail
                || (deleteMutation.error as { message?: string })?.message
                || 'Failed to delete line item.'}
            </Alert>
          )}
        </Stack>
      </HoldActionPromptDialog>
    </>
  )
}
