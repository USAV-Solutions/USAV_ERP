import { useEffect, useRef, useState } from 'react'
import {
  Alert,
  Box,
  Button,
  Chip,
  CircularProgress,
  Divider,
  Link,
  Paper,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  Typography,
} from '@mui/material'
import {
  CheckCircle,
  CloudUpload,
  ContentCut,
  DriveFileMove,
  Error as ErrorIcon,
  Refresh,
} from '@mui/icons-material'
import { useMutation, useQuery } from '@tanstack/react-query'
import {
  getOrderListStatus,
  refreshManualCatalog,
  splitOrderDocuments,
  transferFulfilledOrders,
  uploadOrderList,
  type OrderListMessageStatus,
  type SplitDocumentsReport,
} from '../../api/orderList'

interface BannerMessage {
  severity: OrderListMessageStatus
  text: string
}

function extractApiError(error: unknown): string {
  if (!error || typeof error !== 'object') return 'Unknown error'
  const err = error as { message?: string; response?: { data?: { detail?: string } } }
  return err.response?.data?.detail || err.message || 'Request failed'
}

export default function OrderListPanel() {
  const orderFileRef = useRef<HTMLInputElement>(null)
  const slipFilesRef = useRef<HTMLInputElement>(null)
  const labelFilesRef = useRef<HTMLInputElement>(null)

  const [orderFile, setOrderFile] = useState<File | null>(null)
  const [packingSlips, setPackingSlips] = useState<File[]>([])
  const [labels, setLabels] = useState<File[]>([])
  const [dateFolder, setDateFolder] = useState('')
  const [banner, setBanner] = useState<BannerMessage | null>(null)
  const [splitReport, setSplitReport] = useState<SplitDocumentsReport | null>(null)

  const { data: statusData } = useQuery({
    queryKey: ['orderListStatus'],
    queryFn: getOrderListStatus,
  })

  useEffect(() => {
    if (statusData?.date_folder_name && !dateFolder) {
      setDateFolder(statusData.date_folder_name)
    }
  }, [statusData, dateFolder])

  const dailySheetName = statusData?.daily_sheet_name ?? 'Sheet_MM_DD_YYYY'
  const defaultDateFolder = statusData?.date_folder_name ?? ''

  const uploadMutation = useMutation({
    mutationFn: (file: File) => uploadOrderList(file),
    onSuccess: (res) => {
      setBanner({ severity: res.status, text: res.message })
      setOrderFile(null)
      if (orderFileRef.current) orderFileRef.current.value = ''
    },
    onError: (err) => setBanner({ severity: 'error', text: extractApiError(err) }),
  })

  const splitMutation = useMutation({
    mutationFn: () =>
      splitOrderDocuments({
        dateFolder: dateFolder.trim() || defaultDateFolder,
        packingSlips,
        labels,
      }),
    onSuccess: (res) => {
      setBanner({ severity: res.status, text: res.message })
      setSplitReport(res.report)
      setPackingSlips([])
      setLabels([])
      if (slipFilesRef.current) slipFilesRef.current.value = ''
      if (labelFilesRef.current) labelFilesRef.current.value = ''
    },
    onError: (err) => setBanner({ severity: 'error', text: extractApiError(err) }),
  })

  const refreshManualsMutation = useMutation({
    mutationFn: refreshManualCatalog,
    onSuccess: (res) => setBanner({ severity: res.status, text: res.message }),
    onError: (err) => setBanner({ severity: 'error', text: extractApiError(err) }),
  })

  const transferMutation = useMutation({
    mutationFn: transferFulfilledOrders,
    onSuccess: (res) => setBanner({ severity: res.status, text: res.message }),
    onError: (err) => setBanner({ severity: 'error', text: extractApiError(err) }),
  })

  const anyLoading =
    uploadMutation.isPending ||
    splitMutation.isPending ||
    refreshManualsMutation.isPending ||
    transferMutation.isPending

  return (
    <Stack spacing={3}>
      {/* Readiness chips */}
      {statusData && (
        <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
          <Chip
            size="small"
            icon={statusData.credentials_found ? <CheckCircle /> : <ErrorIcon />}
            color={statusData.credentials_found ? 'success' : 'error'}
            variant="outlined"
            label={`Google Sheets Credentials: ${statusData.credentials_found ? 'Ready' : 'Missing'}`}
          />
          <Chip
            size="small"
            icon={statusData.drive_token_found ? <CheckCircle /> : <ErrorIcon />}
            color={statusData.drive_token_found ? 'success' : 'warning'}
            variant="outlined"
            label={`Google Drive OAuth: ${statusData.drive_token_found ? 'Ready' : 'Fallback / Missing'}`}
          />
          <Chip
            size="small"
            variant="outlined"
            color={statusData.synology_configured ? 'success' : 'default'}
            label={`Synology Backup: ${statusData.synology_configured ? 'Configured' : 'Optional (Off)'}`}
          />
        </Stack>
      )}

      {banner && (
        <Alert severity={banner.severity} onClose={() => setBanner(null)}>
          {banner.text}
        </Alert>
      )}

      {/* Split & Upload Report */}
      {splitReport && (
        <Paper sx={{ p: 3 }}>
          <Typography variant="h6" gutterBottom>
            Split &amp; Upload Summary ({splitReport.date_folder})
          </Typography>

          {splitReport.labels_uploaded.length > 0 && (
            <Box sx={{ mt: 2 }}>
              <Typography variant="subtitle1" fontWeight={600} gutterBottom>
                Matched Shipping Labels ({splitReport.labels_uploaded.length})
              </Typography>
              <TableContainer>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Platform</TableCell>
                      <TableCell>Order #</TableCell>
                      <TableCell>Recipient</TableCell>
                      <TableCell>Tracking #</TableCell>
                      <TableCell>Match</TableCell>
                      <TableCell>Drive File</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {splitReport.labels_uploaded.map((item, idx) => (
                      <TableRow key={`${item.order_number}-${idx}`}>
                        <TableCell>{item.platform}</TableCell>
                        <TableCell>{item.order_number}</TableCell>
                        <TableCell>{item.recipient_name}</TableCell>
                        <TableCell>{item.tracking_number || '—'}</TableCell>
                        <TableCell>{item.match_reason}</TableCell>
                        <TableCell>
                          <Link href={item.url} target="_blank" rel="noopener">
                            {item.filename}
                          </Link>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </TableContainer>
            </Box>
          )}

          {splitReport.packing_slips_uploaded.length > 0 && (
            <Box sx={{ mt: 2 }}>
              <Typography variant="subtitle1" fontWeight={600} gutterBottom>
                Split Packing Slips ({splitReport.packing_slips_uploaded.length})
              </Typography>
              {splitReport.manual_overrides_url && (
                <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
                  Missing or wrong manual QR? Add a 1-line rule in the{' '}
                  <Link href={splitReport.manual_overrides_url} target="_blank" rel="noopener">
                    Manual_Overrides sheet tab
                  </Link>
                  .
                </Typography>
              )}
              <TableContainer>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Platform</TableCell>
                      <TableCell>Order #</TableCell>
                      <TableCell>Recipient</TableCell>
                      <TableCell>Manual QR</TableCell>
                      <TableCell>Drive File</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {splitReport.packing_slips_uploaded.map((item, idx) => (
                      <TableRow key={`${item.order_number}-${idx}`}>
                        <TableCell>{item.platform}</TableCell>
                        <TableCell>{item.order_number}</TableCell>
                        <TableCell>{item.recipient_name}</TableCell>
                        <TableCell>
                          {item.manual_url ? (
                            <>
                              <Link href={item.manual_url} target="_blank" rel="noopener">
                                {item.manual_name}
                              </Link>{' '}
                              ({item.manual_type === 'folder' ? 'Folder' : 'PDF'} · {item.manual_reason})
                            </>
                          ) : (
                            '—'
                          )}
                        </TableCell>
                        <TableCell>
                          <Link href={item.url} target="_blank" rel="noopener">
                            {item.filename}
                          </Link>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </TableContainer>
            </Box>
          )}

          {splitReport.synology_uploaded && splitReport.synology_uploaded.length > 0 && (
            <Box sx={{ mt: 2 }}>
              <Typography variant="subtitle1" fontWeight={600} gutterBottom>
                Uncut PDFs Uploaded to Synology NAS ({splitReport.synology_uploaded.length})
              </Typography>
              <TableContainer>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Marketplace Folder</TableCell>
                      <TableCell>Filename</TableCell>
                      <TableCell>Synology Path</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {splitReport.synology_uploaded.map((item, idx) => (
                      <TableRow key={`${item.filename}-${idx}`}>
                        <TableCell>{item.marketplace}</TableCell>
                        <TableCell>{item.filename}</TableCell>
                        <TableCell>
                          <code>{item.path}</code>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </TableContainer>
            </Box>
          )}

          {splitReport.unmatched.length > 0 && (
            <Box sx={{ mt: 2 }}>
              <Typography variant="subtitle1" fontWeight={600} gutterBottom>
                Unmatched Pages ({splitReport.unmatched.length})
              </Typography>
              <TableContainer>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Type</TableCell>
                      <TableCell>Source PDF</TableCell>
                      <TableCell>Page</TableCell>
                      <TableCell>Reason</TableCell>
                      <TableCell>Saved Copy</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {splitReport.unmatched.map((item, idx) => (
                      <TableRow key={`${item.source_file}-${item.page_number}-${idx}`}>
                        <TableCell>{item.doc_type}</TableCell>
                        <TableCell>{item.source_file}</TableCell>
                        <TableCell>{item.page_number}</TableCell>
                        <TableCell>{item.reason}</TableCell>
                        <TableCell>
                          {item.url ? (
                            <Link href={item.url} target="_blank" rel="noopener">
                              {item.filename}
                            </Link>
                          ) : (
                            item.filename
                          )}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </TableContainer>
            </Box>
          )}

          {splitReport.inserted_missing_orders && splitReport.inserted_missing_orders.length > 0 && (
            <Typography variant="body2" sx={{ mt: 2 }}>
              <strong>Auto-added to &apos;{splitReport.daily_sheet_name}&apos;:</strong>{' '}
              {splitReport.inserted_missing_orders.join(', ')}
            </Typography>
          )}

          {splitReport.tracking_not_found_in_sheet && splitReport.tracking_not_found_in_sheet.length > 0 && (
            <Typography variant="body2" sx={{ mt: 1 }}>
              <strong>Note:</strong> Tracking numbers uploaded to Drive, but order not found in{' '}
              <strong>&apos;{splitReport.daily_sheet_name}&apos;</strong>:{' '}
              {splitReport.tracking_not_found_in_sheet.join(', ')}
            </Typography>
          )}

          {splitReport.errors.length > 0 && (
            <Alert severity="error" sx={{ mt: 2 }}>
              <ul style={{ margin: 0, paddingLeft: 18 }}>
                {splitReport.errors.map((err, idx) => (
                  <li key={idx}>{err}</li>
                ))}
              </ul>
            </Alert>
          )}
        </Paper>
      )}

      {/* Card 1: Generate Daily Order List & Drive Folders */}
      <Paper sx={{ p: 3 }}>
        <Typography variant="h6" gutterBottom>
          1. Generate Daily Order List &amp; Drive Folders
        </Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          Upload a CSV/Excel order export to create today&apos;s sheet (<strong>{dailySheetName}</strong>) and
          automatically create <code>{defaultDateFolder}/&lt;Platform&gt;/&lt;Order #&gt;</code> folders in Google
          Drive.
        </Typography>
        <input
          ref={orderFileRef}
          type="file"
          accept=".csv,.xlsx,.xls"
          style={{ display: 'none' }}
          onChange={(e) => setOrderFile(e.target.files?.[0] ?? null)}
        />
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2} alignItems={{ sm: 'center' }}>
          <Button
            variant="outlined"
            startIcon={<CloudUpload />}
            onClick={() => orderFileRef.current?.click()}
            disabled={anyLoading}
          >
            {orderFile ? orderFile.name : 'Select CSV / Excel File'}
          </Button>
          <Button
            variant="contained"
            disabled={!orderFile || anyLoading}
            onClick={() => orderFile && uploadMutation.mutate(orderFile)}
            startIcon={uploadMutation.isPending ? <CircularProgress size={16} /> : undefined}
          >
            Process Order List &amp; Create Folders
          </Button>
        </Stack>
      </Paper>

      {/* Card 2: Split & Upload Packing Slips and Labels */}
      <Paper sx={{ p: 3 }}>
        <Typography variant="h6" gutterBottom>
          2. Split &amp; Upload Packing Slips and Labels
        </Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          Upload bulk Packing Slip PDF(s) and/or Shipping Label PDF(s). Pages are automatically split into each
          order&apos;s Drive folder, and tracking numbers are filled as clickable label links in{' '}
          <strong>{dailySheetName}</strong>.
        </Typography>

        <Stack spacing={2}>
          <TextField
            label="Target Date Folder / Sheet Date (MM_DD_YYYY)"
            size="small"
            value={dateFolder}
            onChange={(e) => setDateFolder(e.target.value)}
            sx={{ maxWidth: 320 }}
            disabled={anyLoading}
          />

          <input
            ref={slipFilesRef}
            type="file"
            accept=".pdf"
            multiple
            style={{ display: 'none' }}
            onChange={(e) => setPackingSlips(Array.from(e.target.files ?? []))}
          />
          <input
            ref={labelFilesRef}
            type="file"
            accept=".pdf"
            multiple
            style={{ display: 'none' }}
            onChange={(e) => setLabels(Array.from(e.target.files ?? []))}
          />

          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2} alignItems={{ sm: 'center' }}>
            <Button
              variant="outlined"
              startIcon={<CloudUpload />}
              onClick={() => slipFilesRef.current?.click()}
              disabled={anyLoading}
            >
              {packingSlips.length > 0
                ? `Packing Slips (${packingSlips.length})`
                : 'Select Packing Slip PDF(s)'}
            </Button>
            <Button
              variant="outlined"
              startIcon={<CloudUpload />}
              onClick={() => labelFilesRef.current?.click()}
              disabled={anyLoading}
            >
              {labels.length > 0 ? `Shipping Labels (${labels.length})` : 'Select Shipping Label PDF(s)'}
            </Button>
          </Stack>

          {(packingSlips.length > 0 || labels.length > 0) && (
            <Typography variant="caption" color="text.secondary">
              {packingSlips.length > 0 && `Slips: ${packingSlips.map((f) => f.name).join(', ')}`}
              {packingSlips.length > 0 && labels.length > 0 && ' | '}
              {labels.length > 0 && `Labels: ${labels.map((f) => f.name).join(', ')}`}
            </Typography>
          )}

          <Divider />

          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
            <Button
              variant="contained"
              startIcon={splitMutation.isPending ? <CircularProgress size={16} /> : <ContentCut />}
              disabled={(packingSlips.length === 0 && labels.length === 0) || anyLoading}
              onClick={() => splitMutation.mutate()}
            >
              Split, Match &amp; Upload to Drive
            </Button>
            <Button
              variant="outlined"
              startIcon={refreshManualsMutation.isPending ? <CircularProgress size={16} /> : <Refresh />}
              disabled={anyLoading}
              onClick={() => refreshManualsMutation.mutate()}
            >
              Refresh Manual Catalog
            </Button>
          </Stack>
        </Stack>
      </Paper>

      {/* Card 3: Transfer Fulfilled Orders */}
      <Paper sx={{ p: 3 }}>
        <Typography variant="h6" gutterBottom>
          3. Transfer Fulfilled Orders
        </Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          Reads today&apos;s sheet (<strong>{dailySheetName}</strong>) and transfers any orders with a tracking number
          to the fulfilled archive sheet.
        </Typography>
        <Button
          variant="contained"
          startIcon={transferMutation.isPending ? <CircularProgress size={16} /> : <DriveFileMove />}
          disabled={anyLoading}
          onClick={() => transferMutation.mutate()}
        >
          Transfer Tracked Orders
        </Button>
      </Paper>
    </Stack>
  )
}
