import { useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  FormControl,
  Grid,
  InputLabel,
  MenuItem,
  Paper,
  Select,
  Stack,
  Switch,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  Typography,
  useTheme,
} from '@mui/material'
import { Plug, Settings2, Upload, FileSpreadsheet } from 'lucide-react'
import {
  ConnectorMode,
  IntegrationConnectorItem,
  listConnectors,
  listImportJobs,
  updateConnector,
  uploadCsvImportJob,
} from '../../api/orbit'
import { MONO_FONT_FAMILY } from '../../theme'

const MODE_OPTIONS: { value: ConnectorMode; label: string }[] = [
  { value: 'MANUAL', label: 'Manual' },
  { value: 'SHEET_IMPORT', label: 'Sheet / CSV' },
  { value: 'API_PULL', label: 'API Auto Pull' },
  { value: 'WEBHOOK', label: 'Live Webhook' },
]

export default function ConnectorHubTab() {
  const theme = useTheme()
  const queryClient = useQueryClient()
  const fileInputRef = useRef<HTMLInputElement | null>(null)

  const [notice, setNotice] = useState<{ severity: 'success' | 'error'; text: string } | null>(null)
  const [editing, setEditing] = useState<IntegrationConnectorItem | null>(null)
  const [configText, setConfigText] = useState('{}')
  const [hasCreds, setHasCreds] = useState(false)

  // CSV Upload bridge state
  const [uploadModule, setUploadModule] = useState('orders')
  const [uploadConnectorId, setUploadConnectorId] = useState<number | ''>('')
  const [selectedFile, setSelectedFile] = useState<File | null>(null)

  const connectorsQuery = useQuery({ queryKey: ['orbit-connectors'], queryFn: listConnectors })
  const jobsQuery = useQuery({ queryKey: ['orbit-import-jobs'], queryFn: () => listImportJobs(20) })

  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: Parameters<typeof updateConnector>[1] }) =>
      updateConnector(id, payload),
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ['orbit-connectors'] })
      queryClient.invalidateQueries({ queryKey: ['orbit-automations'] })
      queryClient.invalidateQueries({ queryKey: ['orbit-summary'] })
      const upgraded = updated.mode === 'API_PULL' || updated.mode === 'WEBHOOK'
      setNotice({
        severity: 'success',
        text: upgraded
          ? `${updated.display_name} switched to ${updated.mode}. Linked automations now run in API-AUTO mode.`
          : `${updated.display_name} updated (${updated.mode}).`,
      })
      setEditing(null)
    },
    onError: () => setNotice({ severity: 'error', text: 'Failed to update connector.' }),
  })

  const uploadMutation = useMutation({
    mutationFn: uploadCsvImportJob,
    onSuccess: (job) => {
      queryClient.invalidateQueries({ queryKey: ['orbit-import-jobs'] })
      queryClient.invalidateQueries({ queryKey: ['orbit-summary'] })
      setSelectedFile(null)
      if (fileInputRef.current) fileInputRef.current.value = ''
      setNotice({
        severity: 'success',
        text: `Imported '${job.source_ref}' (${job.rows_processed} rows parsed) into ${job.target_module}.`,
      })
    },
    onError: () => setNotice({ severity: 'error', text: 'Failed to upload CSV file.' }),
  })

  const handleOpenConfig = (c: IntegrationConnectorItem) => {
    setEditing(c)
    setConfigText(JSON.stringify(c.config_json ?? {}, null, 2))
    setHasCreds(c.has_credentials)
  }

  const handleSaveConfig = () => {
    if (!editing) return
    try {
      const parsed = JSON.parse(configText || '{}')
      updateMutation.mutate({
        id: editing.id,
        payload: { config_json: parsed, has_credentials: hasCreds },
      })
    } catch {
      setNotice({ severity: 'error', text: 'Invalid JSON configuration.' })
    }
  }

  return (
    <Stack spacing={2.5}>
      <Alert severity="info" sx={{ borderRadius: '8px' }}>
        Plug-and-play workflow switching: keep integrations without keys on <strong>Sheet / CSV</strong> or <strong>Manual</strong> today.
        Whenever you switch a connector to <strong>API Auto Pull</strong> or <strong>Live Webhook</strong>, linked scheduled rules automatically upgrade to <strong>API-AUTO</strong>.
      </Alert>

      {notice && (
        <Alert severity={notice.severity} onClose={() => setNotice(null)} sx={{ borderRadius: '8px' }}>
          {notice.text}
        </Alert>
      )}

      {/* Connectors Grid */}
      <Grid container spacing={2}>
        {(connectorsQuery.data ?? []).map((c) => {
          const isApi = c.mode === 'API_PULL' || c.mode === 'WEBHOOK'
          return (
            <Grid item xs={12} md={6} lg={4} key={c.id}>
              <Card sx={{ height: '100%' }}>
                <CardContent sx={{ display: 'flex', flexDirection: 'column', gap: 1.5, height: '100%' }}>
                  <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 1 }}>
                    <Box sx={{ minWidth: 0 }}>
                      <Stack direction="row" spacing={0.75} alignItems="center">
                        <Plug size={14} />
                        <Typography variant="subtitle1" sx={{ fontWeight: 650 }} noWrap>
                          {c.display_name}
                        </Typography>
                      </Stack>
                      <Typography variant="caption" sx={{ fontFamily: MONO_FONT_FAMILY, color: 'text.secondary' }}>
                        {c.provider_key} · {c.category}
                      </Typography>
                    </Box>
                    <Switch
                      size="small"
                      checked={c.is_enabled}
                      onChange={(_, checked) => updateMutation.mutate({ id: c.id, payload: { is_enabled: checked } })}
                    />
                  </Box>

                  <Stack direction="row" spacing={0.75} flexWrap="wrap" useFlexGap>
                    <Chip
                      size="small"
                      label={isApi ? 'API-AUTO' : 'NON-API'}
                      color={isApi ? 'success' : 'warning'}
                      variant="outlined"
                    />
                    <Chip
                      size="small"
                      label={c.has_credentials ? 'Credentials Ready' : 'No API Key Yet'}
                      variant="outlined"
                    />
                  </Stack>

                  <FormControl size="small" fullWidth>
                    <InputLabel>Operating Mode</InputLabel>
                    <Select
                      label="Operating Mode"
                      value={c.mode}
                      onChange={(e) =>
                        updateMutation.mutate({
                          id: c.id,
                          payload: { mode: e.target.value as ConnectorMode },
                        })
                      }
                    >
                      {MODE_OPTIONS.map((opt) => (
                        <MenuItem key={opt.value} value={opt.value}>
                          {opt.label}
                        </MenuItem>
                      ))}
                    </Select>
                  </FormControl>

                  <Box sx={{ mt: 'auto', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <Typography variant="caption" color="text.secondary">
                      {c.last_sync_at ? `Last: ${new Date(c.last_sync_at).toLocaleString()}` : 'Not synced yet'}
                    </Typography>
                    <Button
                      size="small"
                      variant="outlined"
                      startIcon={<Settings2 size={13} />}
                      onClick={() => handleOpenConfig(c)}
                    >
                      Configure
                    </Button>
                  </Box>
                </CardContent>
              </Card>
            </Grid>
          )
        })}
      </Grid>

      {/* Universal Sheet / CSV Bridge */}
      <Paper sx={{ p: 2.25, borderRadius: '10px' }}>
        <Stack direction="row" spacing={1} alignItems="center" sx={{ mb: 1.5 }}>
          <FileSpreadsheet size={18} />
          <Typography variant="subtitle1" sx={{ fontWeight: 650 }}>
            Universal Sheet / CSV Bridge
          </Typography>
        </Stack>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          Upload exports from ShipStation, Amazon, Zoho, or Google Sheets while APIs are pending. Orbit logs headers, row counts, and feeds the Dashboard event pulse.
        </Typography>

        <Stack direction={{ xs: 'column', md: 'row' }} spacing={1.5} alignItems={{ xs: 'stretch', md: 'center' }} sx={{ mb: 2 }}>
          <FormControl size="small" sx={{ minWidth: 160 }}>
            <InputLabel>Target Module</InputLabel>
            <Select label="Target Module" value={uploadModule} onChange={(e) => setUploadModule(e.target.value)}>
              <MenuItem value="orders">Sales / Orders</MenuItem>
              <MenuItem value="inventory">Inventory / Stock</MenuItem>
              <MenuItem value="purchasing">Purchasing / Receiving</MenuItem>
              <MenuItem value="task_calendar">Task Calendar</MenuItem>
            </Select>
          </FormControl>

          <FormControl size="small" sx={{ minWidth: 200 }}>
            <InputLabel>Connector (Optional)</InputLabel>
            <Select
              label="Connector (Optional)"
              value={uploadConnectorId}
              onChange={(e) => setUploadConnectorId(e.target.value as number | '')}
            >
              <MenuItem value="">None (Generic CSV)</MenuItem>
              {(connectorsQuery.data ?? []).map((c) => (
                <MenuItem key={c.id} value={c.id}>
                  {c.display_name}
                </MenuItem>
              ))}
            </Select>
          </FormControl>

          <Button variant="outlined" component="label" sx={{ height: 38 }}>
            {selectedFile ? selectedFile.name : 'Choose CSV File'}
            <input
              ref={fileInputRef}
              hidden
              type="file"
              accept=".csv,text/csv"
              onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
            />
          </Button>

          <Button
            variant="contained"
            startIcon={<Upload size={15} />}
            disabled={!selectedFile || uploadMutation.isPending}
            onClick={() => {
              if (!selectedFile) return
              uploadMutation.mutate({
                file: selectedFile,
                target_module: uploadModule,
                connector_id: uploadConnectorId === '' ? null : Number(uploadConnectorId),
              })
            }}
            sx={{ height: 38 }}
          >
            {uploadMutation.isPending ? 'Uploading...' : 'Import CSV'}
          </Button>
        </Stack>

        <Divider sx={{ mb: 1.5 }} />

        <Typography variant="subtitle2" sx={{ mb: 1 }}>
          Recent Import Jobs
        </Typography>
        <TableContainer>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Source</TableCell>
                <TableCell>Module</TableCell>
                <TableCell>Ref / File</TableCell>
                <TableCell>Status</TableCell>
                <TableCell align="right">Rows</TableCell>
                <TableCell>Created</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {(jobsQuery.data ?? []).map((job) => (
                <TableRow key={job.id}>
                  <TableCell sx={{ fontFamily: MONO_FONT_FAMILY, fontSize: '0.75rem' }}>{job.source_type}</TableCell>
                  <TableCell>{job.target_module}</TableCell>
                  <TableCell sx={{ maxWidth: 220, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{job.source_ref || '—'}</TableCell>
                  <TableCell>
                    <Chip
                      size="small"
                      label={job.status}
                      color={job.status === 'COMPLETED' ? 'success' : job.status === 'NEEDS_MANUAL_ACTION' ? 'warning' : 'default'}
                      variant="outlined"
                    />
                  </TableCell>
                  <TableCell align="right">{job.rows_processed}</TableCell>
                  <TableCell sx={{ color: theme.palette.text.secondary, fontSize: '0.76rem' }}>
                    {new Date(job.created_at).toLocaleString()}
                  </TableCell>
                </TableRow>
              ))}
              {!jobsQuery.data?.length && (
                <TableRow>
                  <TableCell colSpan={6} align="center" sx={{ py: 2, color: 'text.secondary' }}>
                    No import jobs logged yet.
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </TableContainer>
      </Paper>

      {/* Connector Config Dialog */}
      <Dialog open={Boolean(editing)} onClose={() => setEditing(null)} maxWidth="sm" fullWidth>
        <DialogTitle>Configure {editing?.display_name}</DialogTitle>
        <DialogContent sx={{ display: 'flex', flexDirection: 'column', gap: 2, pt: '12px !important' }}>
          <Stack direction="row" justifyContent="space-between" alignItems="center">
            <Typography variant="body2">API Credentials Ready</Typography>
            <Switch checked={hasCreds} onChange={(_, checked) => setHasCreds(checked)} />
          </Stack>
          <TextField
            label="Connector Config JSON (watch_folder, file_glob, sheet_url, etc.)"
            multiline
            minRows={6}
            value={configText}
            onChange={(e) => setConfigText(e.target.value)}
            InputProps={{ sx: { fontFamily: MONO_FONT_FAMILY, fontSize: '0.8rem' } }}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setEditing(null)}>Cancel</Button>
          <Button variant="contained" onClick={handleSaveConfig} disabled={updateMutation.isPending}>
            Save Config
          </Button>
        </DialogActions>
      </Dialog>
    </Stack>
  )
}
