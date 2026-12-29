/**
 * BuyLabelDialog – ShipStation v2 rate shopping, label purchase & void modal for an order.
 */
import { useEffect, useMemo, useState } from 'react'
import {
  Alert,
  Box,
  Button,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  FormControl,
  InputLabel,
  List,
  ListItemButton,
  ListItemText,
  MenuItem,
  Radio,
  Select,
  Stack,
  TextField,
  Typography,
} from '@mui/material'
import { LocalShipping, OpenInNew, DeleteOutline } from '@mui/icons-material'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getOrder } from '../../api/orders'
import {
  buyOrderShippingLabel,
  getOrderShippingRates,
  voidOrderShippingLabel,
  type PurchasedLabelResponse,
  type RateQuote,
} from '../../api/shipping'
import type { OrderDetail } from '../../types/orders'

interface BuyLabelDialogProps {
  open: boolean
  orderId: number | null
  onClose: () => void
}

interface StoredLabelMeta {
  label_id?: string
  tracking_number?: string | null
  carrier?: string | null
  carrier_code?: string | null
  service_code?: string | null
  shipping_cost?: number | null
  currency?: string
  label_download?: Record<string, string>
  voided?: boolean
}

function extractErrorMessage(err: unknown, fallback: string): string {
  const maybeAxios = err as { response?: { data?: { detail?: string } }; message?: string }
  return maybeAxios?.response?.data?.detail || maybeAxios?.message || fallback
}

export default function BuyLabelDialog({ open, orderId, onClose }: BuyLabelDialogProps) {
  const queryClient = useQueryClient()

  const { data: order, isLoading: loadingOrder } = useQuery<OrderDetail>({
    queryKey: ['order', orderId],
    queryFn: () => getOrder(orderId as number),
    enabled: open && orderId !== null,
  })

  // Editable ship-to fields
  const [name, setName] = useState('')
  const [address1, setAddress1] = useState('')
  const [address2, setAddress2] = useState('')
  const [city, setCity] = useState('')
  const [stateCode, setStateCode] = useState('')
  const [postalCode, setPostalCode] = useState('')
  const [countryCode, setCountryCode] = useState('US')
  const [phone, setPhone] = useState('')

  // Package & label fields
  const [weightLb, setWeightLb] = useState('1')
  const [weightOz, setWeightOz] = useState('0')
  const [lengthIn, setLengthIn] = useState('10')
  const [widthIn, setWidthIn] = useState('8')
  const [heightIn, setHeightIn] = useState('6')
  const [insuredValue, setInsuredValue] = useState('')
  const [labelFormat, setLabelFormat] = useState<'pdf' | 'zpl'>('pdf')

  // Quote & purchase state
  const [rates, setRates] = useState<RateQuote[]>([])
  const [warnings, setWarnings] = useState<string[]>([])
  const [selectedRateId, setSelectedRateId] = useState<string>('')
  const [purchased, setPurchased] = useState<PurchasedLabelResponse | null>(null)
  const [confirmVoid, setConfirmVoid] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  useEffect(() => {
    if (!open || !order) return
    setName(order.customer_name || '')
    setAddress1(order.shipping_address_line1 || '')
    setAddress2(order.shipping_address_line2 || '')
    setCity(order.shipping_city || '')
    setStateCode(order.shipping_state || '')
    setPostalCode(order.shipping_postal_code || '')
    const rawCountry = (order.shipping_country || 'US').trim().toUpperCase()
    setCountryCode(rawCountry.length === 2 ? rawCountry : 'US')
    setPhone('')
    setRates([])
    setWarnings([])
    setSelectedRateId('')
    setPurchased(null)
    setConfirmVoid(false)
    setErrorMsg(null)
  }, [open, order])

  const activeLabel: StoredLabelMeta | null = useMemo(() => {
    const meta = order?.packing_metadata?.shipstation_label
    if (!meta || typeof meta !== 'object') return null
    const typed = meta as StoredLabelMeta
    if (!typed.label_id || typed.voided) return null
    return typed
  }, [order])

  const selectedRate = useMemo(
    () => rates.find((r) => r.rate_id === selectedRateId) || null,
    [rates, selectedRateId],
  )

  const ratesMutation = useMutation({
    mutationFn: () => {
      const totalOz = Math.max(0.1, (Number(weightLb) || 0) * 16 + (Number(weightOz) || 0))
      const l = Number(lengthIn)
      const w = Number(widthIn)
      const h = Number(heightIn)
      const ins = Number(insuredValue)
      return getOrderShippingRates(orderId as number, {
        weight_oz: totalOz,
        length_in: l > 0 ? l : undefined,
        width_in: w > 0 ? w : undefined,
        height_in: h > 0 ? h : undefined,
        insured_value: ins > 0 ? ins : undefined,
        ship_to: {
          name: name.trim() || undefined,
          address_line1: address1.trim() || undefined,
          address_line2: address2.trim() || undefined,
          city_locality: city.trim() || undefined,
          state_province: stateCode.trim() || undefined,
          postal_code: postalCode.trim() || undefined,
          country_code: countryCode.trim() || 'US',
          phone: phone.trim() || undefined,
        },
      })
    },
    onSuccess: (res) => {
      setErrorMsg(null)
      setRates(res.rates)
      setWarnings(res.warnings || [])
      setSelectedRateId(res.rates[0]?.rate_id || '')
    },
    onError: (err) => {
      setErrorMsg(extractErrorMessage(err, 'Failed to fetch shipping rates.'))
    },
  })

  const buyMutation = useMutation({
    mutationFn: () =>
      buyOrderShippingLabel(orderId as number, {
        rate_id: selectedRateId,
        label_format: labelFormat,
        label_layout: '4x6',
      }),
    onSuccess: (res) => {
      setErrorMsg(null)
      setPurchased(res)
      queryClient.invalidateQueries({ queryKey: ['order', orderId] })
      queryClient.invalidateQueries({ queryKey: ['orders'] })
    },
    onError: (err) => {
      setErrorMsg(extractErrorMessage(err, 'Failed to purchase shipping label.'))
    },
  })

  const voidMutation = useMutation({
    mutationFn: () => voidOrderShippingLabel(orderId as number),
    onSuccess: () => {
      setErrorMsg(null)
      setConfirmVoid(false)
      setPurchased(null)
      queryClient.invalidateQueries({ queryKey: ['order', orderId] })
      queryClient.invalidateQueries({ queryKey: ['orders'] })
    },
    onError: (err) => {
      setErrorMsg(extractErrorMessage(err, 'Failed to void shipping label.'))
    },
  })

  const pdfUrl =
    purchased?.label_download?.pdf ||
    purchased?.label_download?.href ||
    activeLabel?.label_download?.pdf ||
    activeLabel?.label_download?.href ||
    ''

  return (
    <Dialog open={open} onClose={onClose} maxWidth="md" fullWidth>
      <DialogTitle sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
        <LocalShipping fontSize="small" />
        Shipping Label {order ? `— ${order.external_order_number || order.external_order_id}` : ''}
      </DialogTitle>
      <DialogContent dividers>
        {loadingOrder ? (
          <Box sx={{ display: 'flex', justifyContent: 'center', py: 4 }}>
            <CircularProgress size={28} />
          </Box>
        ) : !order ? (
          <Alert severity="error">Order not found.</Alert>
        ) : (
          <Stack spacing={2}>
            {errorMsg && <Alert severity="error">{errorMsg}</Alert>}

            {/* Existing active label or freshly purchased label */}
            {(purchased || activeLabel) && (
              <Alert
                severity="success"
                action={
                  <Stack direction="row" spacing={1}>
                    {pdfUrl && (
                      <Button
                        size="small"
                        color="inherit"
                        variant="outlined"
                        startIcon={<OpenInNew fontSize="small" />}
                        component="a"
                        href={pdfUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        Open 4×6 Label PDF
                      </Button>
                    )}
                    {!confirmVoid ? (
                      <Button
                        size="small"
                        color="error"
                        variant="outlined"
                        startIcon={<DeleteOutline fontSize="small" />}
                        onClick={() => setConfirmVoid(true)}
                      >
                        Void Label
                      </Button>
                    ) : (
                      <Button
                        size="small"
                        color="error"
                        variant="contained"
                        disabled={voidMutation.isPending}
                        onClick={() => voidMutation.mutate()}
                      >
                        {voidMutation.isPending ? 'Voiding…' : 'Confirm Void'}
                      </Button>
                    )}
                  </Stack>
                }
              >
                <Typography variant="subtitle2">
                  {purchased ? 'Label Purchased' : 'Active ShipStation Label'}
                </Typography>
                <Typography variant="body2">
                  Carrier: <strong>{purchased?.carrier || activeLabel?.carrier || activeLabel?.carrier_code || '—'}</strong>
                  {' · '}Service: {purchased?.service_code || activeLabel?.service_code || '—'}
                  {' · '}Tracking: <strong>{purchased?.tracking_number || activeLabel?.tracking_number || '—'}</strong>
                  {(purchased?.shipping_cost ?? activeLabel?.shipping_cost) != null && (
                    <>
                      {' · '}Cost: ${Number(purchased?.shipping_cost ?? activeLabel?.shipping_cost).toFixed(2)}
                    </>
                  )}
                </Typography>
              </Alert>
            )}

            {/* Ship-to & package form (shown when no active label is present) */}
            {!purchased && !activeLabel && (
              <>
                <Typography variant="subtitle2">Ship To</Typography>
                <Stack spacing={1.5}>
                  <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5}>
                    <TextField label="Name" size="small" fullWidth value={name} onChange={(e) => setName(e.target.value)} />
                    <TextField label="Phone" size="small" sx={{ minWidth: 160 }} value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="Optional" />
                  </Stack>
                  <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5}>
                    <TextField label="Address Line 1" size="small" fullWidth value={address1} onChange={(e) => setAddress1(e.target.value)} />
                    <TextField label="Address Line 2" size="small" fullWidth value={address2} onChange={(e) => setAddress2(e.target.value)} />
                  </Stack>
                  <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5}>
                    <TextField label="City" size="small" fullWidth value={city} onChange={(e) => setCity(e.target.value)} />
                    <TextField label="State" size="small" sx={{ width: 110 }} value={stateCode} onChange={(e) => setStateCode(e.target.value)} />
                    <TextField label="ZIP / Postal" size="small" sx={{ width: 150 }} value={postalCode} onChange={(e) => setPostalCode(e.target.value)} />
                    <TextField label="Country" size="small" sx={{ width: 90 }} value={countryCode} onChange={(e) => setCountryCode(e.target.value)} />
                  </Stack>
                </Stack>

                <Divider />
                <Typography variant="subtitle2">Package & Format</Typography>
                <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5} alignItems="center">
                  <TextField label="Weight (lb)" size="small" type="number" sx={{ width: 110 }} value={weightLb} onChange={(e) => setWeightLb(e.target.value)} inputProps={{ min: 0, step: 1 }} />
                  <TextField label="Weight (oz)" size="small" type="number" sx={{ width: 110 }} value={weightOz} onChange={(e) => setWeightOz(e.target.value)} inputProps={{ min: 0, step: 0.1 }} />
                  <TextField label="L (in)" size="small" type="number" sx={{ width: 90 }} value={lengthIn} onChange={(e) => setLengthIn(e.target.value)} />
                  <TextField label="W (in)" size="small" type="number" sx={{ width: 90 }} value={widthIn} onChange={(e) => setWidthIn(e.target.value)} />
                  <TextField label="H (in)" size="small" type="number" sx={{ width: 90 }} value={heightIn} onChange={(e) => setHeightIn(e.target.value)} />
                  <TextField label="Insurance ($)" size="small" type="number" sx={{ width: 120 }} value={insuredValue} onChange={(e) => setInsuredValue(e.target.value)} placeholder="0.00" />
                  <FormControl size="small" sx={{ width: 110 }}>
                    <InputLabel>Format</InputLabel>
                    <Select value={labelFormat} label="Format" onChange={(e) => setLabelFormat(e.target.value as 'pdf' | 'zpl')}>
                      <MenuItem value="pdf">PDF 4×6</MenuItem>
                      <MenuItem value="zpl">ZPL 4×6</MenuItem>
                    </Select>
                  </FormControl>
                </Stack>

                <Box>
                  <Button
                    variant="outlined"
                    onClick={() => ratesMutation.mutate()}
                    disabled={ratesMutation.isPending}
                    startIcon={ratesMutation.isPending ? <CircularProgress size={16} /> : <LocalShipping />}
                  >
                    {ratesMutation.isPending ? 'Getting Rates…' : 'Get Rates'}
                  </Button>
                </Box>

                {warnings.length > 0 && (
                  <Alert severity="warning">
                    {warnings.join(' · ')}
                  </Alert>
                )}

                {rates.length > 0 && (
                  <Box sx={{ border: 1, borderColor: 'divider', borderRadius: 1, maxHeight: 280, overflowY: 'auto' }}>
                    <List dense disablePadding>
                      {rates.map((r) => {
                        const selected = r.rate_id === selectedRateId
                        return (
                          <ListItemButton
                            key={r.rate_id}
                            selected={selected}
                            onClick={() => setSelectedRateId(r.rate_id)}
                            divider
                          >
                            <Radio checked={selected} size="small" sx={{ mr: 1 }} />
                            <ListItemText
                              primary={
                                <Stack direction="row" spacing={1} alignItems="center">
                                  <Chip size="small" label={r.carrier_friendly_name || r.carrier_code || 'Carrier'} />
                                  <Typography variant="body2" fontWeight={500}>
                                    {r.service_type || r.service_code}
                                  </Typography>
                                </Stack>
                              }
                              secondary={
                                r.delivery_days != null
                                  ? `Est. ${r.delivery_days} day${r.delivery_days === 1 ? '' : 's'}${r.guaranteed_service ? ' · Guaranteed' : ''}`
                                  : r.estimated_delivery_date || 'Standard transit'
                              }
                            />
                            <Typography variant="subtitle2" fontWeight={600}>
                              ${r.total_amount.toFixed(2)}
                            </Typography>
                          </ListItemButton>
                        )
                      })}
                    </List>
                  </Box>
                )}
              </>
            )}
          </Stack>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Close</Button>
        {!purchased && !activeLabel && (
          <Button
            variant="contained"
            disabled={!selectedRate || buyMutation.isPending}
            onClick={() => buyMutation.mutate()}
            startIcon={buyMutation.isPending ? <CircularProgress size={16} color="inherit" /> : undefined}
          >
            {buyMutation.isPending
              ? 'Purchasing…'
              : selectedRate
                ? `Buy Label ($${selectedRate.total_amount.toFixed(2)})`
                : 'Buy Label'}
          </Button>
        )}
      </DialogActions>
    </Dialog>
  )
}
