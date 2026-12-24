import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Alert,
  Box,
  Button,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  Drawer,
  FormControl,
  IconButton,
  InputLabel,
  MenuItem,
  Paper,
  Select,
  Stack,
  Switch,
  Tab,
  Tabs,
  TextField,
  Tooltip,
  Typography,
  alpha,
  useTheme,
} from '@mui/material'
import {
  CheckCircle2,
  Clock,
  Filter,
  Inbox,
  Mail,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  Star,
  Trash2,
} from 'lucide-react'
import {
  approveSuggestedTask,
  connectImapAccount,
  createMailRule,
  deleteMailAccount,
  deleteMailRule,
  dismissSuggestedTask,
  EmailAccountItem,
  EmailMessageItem,
  EmailWorkingHours,
  fetchMailProviderStatus,
  listMailAccounts,
  listMailMessages,
  listMailRules,
  patchMailMessage,
  scanMailForTaskSuggestions,
  seedSampleUsavInbox,
  startGoogleMailOAuth,
  startZohoMailOAuth,
  syncMailAccount,
  TaskPriority,
  TriageBucket,
  updateMailAccount,
} from '../api/orbit'
import { useOrbitTabs } from '../context/OrbitTabsContext'
import { MONO_FONT_FAMILY } from '../theme'

const ALL_DAYS = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN']

const BUCKET_COLOR: Record<TriageBucket, 'primary' | 'info' | 'default'> = {
  FOCUS: 'primary',
  SIGNAL: 'info',
  NOISE: 'default',
}

export default function OrbitMail() {
  const theme = useTheme()
  const isDark = theme.palette.mode === 'dark'
  const queryClient = useQueryClient()
  const { openTab } = useOrbitTabs()

  const [bucket, setBucket] = useState<'ALL' | TriageBucket>('FOCUS')
  const [selectedAccountId, setSelectedAccountId] = useState<number | undefined>(undefined)
  const [onlyStarred, setOnlyStarred] = useState(false)
  const [onlySuggested, setOnlySuggested] = useState(false)
  const [search, setSearch] = useState('')
  const [selectedMsgId, setSelectedMsgId] = useState<number | null>(null)
  const [notice, setNotice] = useState<{ severity: 'success' | 'info' | 'warning' | 'error'; text: string } | null>(null)

  // Connect Account dialog
  const [connectOpen, setConnectOpen] = useState(false)
  const [connectTab, setConnectTab] = useState(0) // 0=Google, 1=Zoho, 2=IMAP
  const [imapEmail, setImapEmail] = useState('')
  const [imapHost, setImapHost] = useState('imap.gmail.com')
  const [imapPort, setImapPort] = useState(993)
  const [imapPassword, setImapPassword] = useState('')

  // Working Hours dialog
  const [whAccount, setWhAccount] = useState<EmailAccountItem | null>(null)
  const [whDraft, setWhDraft] = useState<EmailWorkingHours>({
    enabled: true,
    start: '08:00',
    end: '18:00',
    days: ['MON', 'TUE', 'WED', 'THU', 'FRI'],
    timezone: 'Asia/Ho_Chi_Minh',
    auto_suggest_tasks: true,
  })

  // Filter Rules drawer
  const [rulesOpen, setRulesOpen] = useState(false)
  const [ruleName, setRuleName] = useState('')
  const [ruleSender, setRuleSender] = useState('')
  const [ruleSubject, setRuleSubject] = useState('')
  const [ruleBucket, setRuleBucket] = useState<TriageBucket>('NOISE')

  // Editable task suggestion state
  const [editTitle, setEditTitle] = useState('')
  const [editPriority, setEditPriority] = useState<TaskPriority>('HIGH')
  const [editModule, setEditModule] = useState('task_calendar')

  const providerQuery = useQuery({ queryKey: ['mail-providers'], queryFn: fetchMailProviderStatus })
  const accountsQuery = useQuery({ queryKey: ['mail-accounts'], queryFn: listMailAccounts })
  const rulesQuery = useQuery({ queryKey: ['mail-rules'], queryFn: listMailRules })
  const messagesQuery = useQuery({
    queryKey: ['mail-messages', bucket, selectedAccountId, onlyStarred, onlySuggested, search],
    queryFn: () =>
      listMailMessages({
        bucket,
        account_id: selectedAccountId,
        only_starred: onlyStarred || undefined,
        only_suggested: onlySuggested || undefined,
        search: search.trim() || undefined,
      }),
  })

  const messages = messagesQuery.data?.items ?? []
  const counts = messagesQuery.data?.counts ?? { ALL: 0, FOCUS: 0, SIGNAL: 0, NOISE: 0, SUGGESTED: 0 }

  const selectedMsg: EmailMessageItem | null = useMemo(
    () => messages.find((m) => m.id === selectedMsgId) ?? messages[0] ?? null,
    [messages, selectedMsgId]
  )

  const handleSelectMessage = (msg: EmailMessageItem) => {
    setSelectedMsgId(msg.id)
    if (msg.suggested_task_json) {
      setEditTitle(msg.suggested_task_json.title)
      setEditPriority(msg.suggested_task_json.priority)
      setEditModule(msg.suggested_task_json.module_key)
    } else {
      setEditTitle(msg.subject)
      setEditPriority('MEDIUM')
      setEditModule('task_calendar')
    }
    if (!msg.is_read) {
      patchMutation.mutate({ id: msg.id, payload: { is_read: true } })
    }
  }

  const refreshMail = () => {
    queryClient.invalidateQueries({ queryKey: ['mail-messages'] })
    queryClient.invalidateQueries({ queryKey: ['mail-accounts'] })
    queryClient.invalidateQueries({ queryKey: ['orbit-tasks'] })
    queryClient.invalidateQueries({ queryKey: ['orbit-summary'] })
  }

  const imapMutation = useMutation({
    mutationFn: connectImapAccount,
    onSuccess: (acct) => {
      refreshMail()
      setConnectOpen(false)
      setImapEmail('')
      setImapPassword('')
      setNotice({ severity: 'success', text: `Connected ${acct.email_address} via IMAP. Click Sync Now to pull inbox.` })
    },
    onError: () => setNotice({ severity: 'error', text: 'Failed to connect IMAP account.' }),
  })

  const syncMutation = useMutation({
    mutationFn: syncMailAccount,
    onSuccess: (res) => {
      refreshMail()
      setNotice({ severity: 'success', text: `Synced ${res.new_messages} new message(s) and triaged into Focus / Signal / Noise.` })
    },
    onError: (err: any) => setNotice({ severity: 'error', text: err?.response?.data?.detail || 'Mail sync failed.' }),
  })

  const demoSeedMutation = useMutation({
    mutationFn: seedSampleUsavInbox,
    onSuccess: (res) => {
      refreshMail()
      setBucket('ALL')
      setNotice({
        severity: 'success',
        text: `Loaded ${res.inserted} sample USAV emails & generated ${res.suggested} AI task suggestion(s).`,
      })
    },
  })

  const scanMutation = useMutation({
    mutationFn: () => scanMailForTaskSuggestions(false),
    onSuccess: (res) => {
      refreshMail()
      setNotice({
        severity: 'info',
        text: `Agent scanned ${res.scanned} message(s) and drafted ${res.suggested} new task suggestion(s).`,
      })
    },
  })

  const patchMutation = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: Parameters<typeof patchMailMessage>[1] }) =>
      patchMailMessage(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['mail-messages'] })
      queryClient.invalidateQueries({ queryKey: ['mail-rules'] })
    },
  })

  const approveMutation = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: Parameters<typeof approveSuggestedTask>[1] }) =>
      approveSuggestedTask(id, payload),
    onSuccess: (task) => {
      refreshMail()
      setNotice({ severity: 'success', text: `Created task '${task.title}' in Task Calendar.` })
    },
  })

  const dismissMutation = useMutation({
    mutationFn: dismissSuggestedTask,
    onSuccess: () => refreshMail(),
  })

  const whMutation = useMutation({
    mutationFn: ({ id, wh }: { id: number; wh: EmailWorkingHours }) =>
      updateMailAccount(id, { working_hours_json: wh }),
    onSuccess: () => {
      refreshMail()
      setWhAccount(null)
      setNotice({ severity: 'success', text: 'Updated Working-Hours AI agent schedule.' })
    },
  })

  const deleteAcctMutation = useMutation({
    mutationFn: deleteMailAccount,
    onSuccess: () => {
      refreshMail()
      setSelectedAccountId(undefined)
    },
  })

  const createRuleMutation = useMutation({
    mutationFn: createMailRule,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['mail-rules'] })
      setRuleName('')
      setRuleSender('')
      setRuleSubject('')
    },
  })

  const deleteRuleMutation = useMutation({
    mutationFn: deleteMailRule,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['mail-rules'] }),
  })

  const handleOAuthSignIn = async (provider: 'google' | 'zoho') => {
    try {
      const res = provider === 'google' ? await startGoogleMailOAuth() : await startZohoMailOAuth()
      window.location.href = res.auth_url
    } catch (err: any) {
      setNotice({
        severity: 'warning',
        text: err?.response?.data?.detail || `${provider} OAuth is not configured on this server yet. Use IMAP App Password below.`,
      })
      setConnectTab(2)
    }
  }

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1.5, height: 'calc(100vh - 140px)', minHeight: 560 }}>
      {/* Top Bar */}
      <Stack direction="row" justifyContent="space-between" alignItems="center" flexWrap="wrap" gap={1}>
        <Stack direction="row" spacing={1} alignItems="center">
          <Mail size={19} />
          <Typography variant="h6" sx={{ fontWeight: 700, fontSize: '1.1rem' }}>
            Orbit Mail
          </Typography>
          <Chip size="small" label="Macro Triage" variant="outlined" />
        </Stack>

        <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
          <Button size="small" variant="outlined" startIcon={<Filter size={14} />} onClick={() => setRulesOpen(true)}>
            Filter Rules ({rulesQuery.data?.length ?? 0})
          </Button>
          <Button
            size="small"
            variant="outlined"
            startIcon={<Sparkles size={14} />}
            disabled={scanMutation.isPending}
            onClick={() => scanMutation.mutate()}
          >
            {scanMutation.isPending ? 'Scanning...' : 'AI Scan Tasks'}
          </Button>
          <Button
            size="small"
            variant="outlined"
            disabled={demoSeedMutation.isPending}
            onClick={() => demoSeedMutation.mutate()}
          >
            Load Sample USAV Inbox
          </Button>
          <Button size="small" variant="contained" startIcon={<Plus size={14} />} onClick={() => setConnectOpen(true)}>
            Connect Mail
          </Button>
        </Stack>
      </Stack>

      {notice && (
        <Alert severity={notice.severity} onClose={() => setNotice(null)} sx={{ borderRadius: '8px', py: 0.25 }}>
          {notice.text}
        </Alert>
      )}

      {/* 3-Pane Macro Layout */}
      <Paper
        sx={{
          flex: 1,
          minHeight: 0,
          display: 'grid',
          gridTemplateColumns: { xs: '1fr', md: '220px 1fr 390px' },
          overflow: 'hidden',
          borderRadius: '10px',
        }}
      >
        {/* LEFT RAIL: Accounts & Folders */}
        <Box
          sx={{
            borderRight: { md: `1px solid ${theme.palette.divider}` },
            borderBottom: { xs: `1px solid ${theme.palette.divider}`, md: 'none' },
            p: 1.5,
            overflowY: 'auto',
            display: 'flex',
            flexDirection: 'column',
            gap: 1.5,
          }}
        >
          <Box>
            <Typography variant="caption" sx={{ fontWeight: 700, textTransform: 'uppercase', color: 'text.secondary', letterSpacing: '0.06em' }}>
              Views
            </Typography>
            <Stack spacing={0.25} sx={{ mt: 0.75 }}>
              <Button
                size="small"
                fullWidth
                startIcon={<Inbox size={14} />}
                variant={!onlyStarred && !onlySuggested ? 'contained' : 'text'}
                onClick={() => { setOnlyStarred(false); setOnlySuggested(false) }}
                sx={{ justifyContent: 'flex-start' }}
              >
                Inbox ({counts.ALL})
              </Button>
              <Button
                size="small"
                fullWidth
                startIcon={<Sparkles size={14} />}
                variant={onlySuggested ? 'contained' : 'text'}
                onClick={() => { setOnlySuggested(true); setOnlyStarred(false); setBucket('ALL') }}
                sx={{ justifyContent: 'flex-start' }}
              >
                AI Suggestions ({counts.SUGGESTED})
              </Button>
              <Button
                size="small"
                fullWidth
                startIcon={<Star size={14} />}
                variant={onlyStarred ? 'contained' : 'text'}
                onClick={() => { setOnlyStarred(true); setOnlySuggested(false) }}
                sx={{ justifyContent: 'flex-start' }}
              >
                Starred
              </Button>
            </Stack>
          </Box>

          <Divider />

          <Box>
            <Typography variant="caption" sx={{ fontWeight: 700, textTransform: 'uppercase', color: 'text.secondary', letterSpacing: '0.06em' }}>
              Connected Accounts
            </Typography>
            <Stack spacing={0.75} sx={{ mt: 0.75 }}>
              {(accountsQuery.data ?? []).map((acct) => {
                const selected = selectedAccountId === acct.id
                return (
                  <Box
                    key={acct.id}
                    onClick={() => setSelectedAccountId(selected ? undefined : acct.id)}
                    sx={{
                      p: 1,
                      borderRadius: '8px',
                      cursor: 'pointer',
                      border: `1px solid ${selected ? theme.palette.primary.main : theme.palette.divider}`,
                      bgcolor: selected ? alpha(theme.palette.primary.main, 0.08) : 'transparent',
                    }}
                  >
                    <Typography variant="caption" fontWeight={650} noWrap display="block">
                      {acct.email_address}
                    </Typography>
                    <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mt: 0.5 }}>
                      <Chip size="small" label={acct.provider.replace('_OAUTH', '')} sx={{ height: 18, fontSize: '0.62rem' }} />
                      <Stack direction="row" spacing={0.25}>
                        <Tooltip title="Working-Hours AI Agent">
                          <IconButton
                            size="small"
                            onClick={(e) => {
                              e.stopPropagation()
                              setWhAccount(acct)
                              setWhDraft(acct.working_hours_json || whDraft)
                            }}
                          >
                            <Clock size={12} />
                          </IconButton>
                        </Tooltip>
                        <Tooltip title="Sync inbox now">
                          <IconButton
                            size="small"
                            disabled={syncMutation.isPending}
                            onClick={(e) => {
                              e.stopPropagation()
                              syncMutation.mutate(acct.id)
                            }}
                          >
                            <RefreshCw size={12} />
                          </IconButton>
                        </Tooltip>
                        <Tooltip title="Remove account">
                          <IconButton
                            size="small"
                            color="error"
                            onClick={(e) => {
                              e.stopPropagation()
                              deleteAcctMutation.mutate(acct.id)
                            }}
                          >
                            <Trash2 size={12} />
                          </IconButton>
                        </Tooltip>
                      </Stack>
                    </Stack>
                  </Box>
                )
              })}
              {!accountsQuery.data?.length && (
                <Typography variant="caption" color="text.secondary">
                  No accounts connected yet. Connect Google, Zoho Mail, IMAP, or click "Load Sample USAV Inbox".
                </Typography>
              )}
            </Stack>
          </Box>
        </Box>

        {/* MIDDLE PANE: Focus / Signal / Noise Tabs + Message List */}
        <Box sx={{ display: 'flex', flexDirection: 'column', minHeight: 0, borderRight: { md: `1px solid ${theme.palette.divider}` } }}>
          <Box sx={{ px: 1.5, pt: 1, borderBottom: `1px solid ${theme.palette.divider}` }}>
            <Stack direction="row" spacing={1} alignItems="center" justifyContent="space-between" flexWrap="wrap">
              <Stack direction="row" spacing={0.75} sx={{ pb: 1 }}>
                {(['FOCUS', 'SIGNAL', 'NOISE', 'ALL'] as const).map((b) => (
                  <Chip
                    key={b}
                    size="small"
                    label={`${b.charAt(0) + b.slice(1).toLowerCase()} (${counts[b]})`}
                    color={bucket === b ? 'primary' : 'default'}
                    variant={bucket === b ? 'filled' : 'outlined'}
                    onClick={() => setBucket(b)}
                  />
                ))}
              </Stack>
              <TextField
                size="small"
                placeholder="Search mail..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                InputProps={{ startAdornment: <Search size={13} style={{ marginRight: 6, opacity: 0.6 }} /> }}
                sx={{ width: { xs: '100%', sm: 190 }, pb: 1 }}
              />
            </Stack>
          </Box>

          <Box sx={{ flex: 1, overflowY: 'auto' }}>
            {messages.map((msg) => {
              const isSelected = selectedMsg?.id === msg.id
              const hasPendingTask = msg.suggested_task_json?.status === 'PENDING'
              return (
                <Box
                  key={msg.id}
                  onClick={() => handleSelectMessage(msg)}
                  sx={{
                    px: 1.75,
                    py: 1.15,
                    cursor: 'pointer',
                    borderBottom: `1px solid ${theme.palette.divider}`,
                    bgcolor: isSelected
                      ? alpha(theme.palette.primary.main, isDark ? 0.16 : 0.08)
                      : 'transparent',
                    '&:hover': { bgcolor: theme.palette.action.hover },
                  }}
                >
                  <Stack direction="row" spacing={1} alignItems="center" justifyContent="space-between">
                    <Stack direction="row" spacing={0.75} alignItems="center" sx={{ minWidth: 0 }}>
                      {!msg.is_read && (
                        <Box sx={{ width: 6, height: 6, borderRadius: '50%', bgcolor: 'primary.main', flexShrink: 0 }} />
                      )}
                      <Typography variant="caption" fontWeight={msg.is_read ? 500 : 700} noWrap sx={{ maxWidth: 160 }}>
                        {msg.sender_name || msg.sender_email || 'Unknown'}
                      </Typography>
                      {hasPendingTask && (
                        <Chip size="small" icon={<Sparkles size={10} />} label="Task" color="primary" variant="outlined" sx={{ height: 18, fontSize: '0.62rem' }} />
                      )}
                    </Stack>
                    <Typography variant="caption" color="text.secondary" sx={{ fontSize: '0.68rem', flexShrink: 0 }}>
                      {msg.received_at ? new Date(msg.received_at).toLocaleDateString() : ''}
                    </Typography>
                  </Stack>
                  <Typography variant="body2" fontWeight={msg.is_read ? 500 : 700} noWrap sx={{ mt: 0.25, fontSize: '0.82rem' }}>
                    {msg.subject}
                  </Typography>
                  <Typography variant="caption" color="text.secondary" noWrap display="block">
                    {msg.snippet}
                  </Typography>
                </Box>
              )
            })}
            {messages.length === 0 && (
              <Box sx={{ p: 4, textAlign: 'center' }}>
                <Typography variant="body2" color="text.secondary">
                  No emails in this view. Try switching to All, or click "Load Sample USAV Inbox" to preview Macro triage & AI task suggestions.
                </Typography>
              </Box>
            )}
          </Box>
        </Box>

        {/* RIGHT PANE: Preview + AI Task Suggestion Card */}
        <Box sx={{ p: 2, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 1.75 }}>
          {selectedMsg ? (
            <>
              <Stack direction="row" justifyContent="space-between" alignItems="flex-start" gap={1}>
                <Box sx={{ minWidth: 0 }}>
                  <Typography variant="subtitle1" sx={{ fontWeight: 700, lineHeight: 1.3 }}>
                    {selectedMsg.subject}
                  </Typography>
                  <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 0.5 }}>
                    From: <strong>{selectedMsg.sender_name}</strong> ({selectedMsg.sender_email})
                  </Typography>
                </Box>
                <IconButton
                  size="small"
                  onClick={() => patchMutation.mutate({ id: selectedMsg.id, payload: { is_starred: !selectedMsg.is_starred } })}
                >
                  <Star size={16} fill={selectedMsg.is_starred ? '#F59E0B' : 'none'} color={selectedMsg.is_starred ? '#F59E0B' : undefined} />
                </IconButton>
              </Stack>

              {/* Macro Bucket Triage Controls */}
              <Stack direction="row" spacing={0.75} alignItems="center" flexWrap="wrap" useFlexGap>
                <Chip
                  size="small"
                  label={`${selectedMsg.triage_bucket} (${selectedMsg.triage_confidence}%)`}
                  color={BUCKET_COLOR[selectedMsg.triage_bucket]}
                />
                {(['FOCUS', 'SIGNAL', 'NOISE'] as const)
                  .filter((b) => b !== selectedMsg.triage_bucket)
                  .map((b) => (
                    <Button
                      key={b}
                      size="small"
                      variant="outlined"
                      onClick={() =>
                        patchMutation.mutate({
                          id: selectedMsg.id,
                          payload: { triage_bucket: b, create_sender_rule: true },
                        })
                      }
                    >
                      Always {b.charAt(0) + b.slice(1).toLowerCase()}
                    </Button>
                  ))}
              </Stack>
              {selectedMsg.triage_reason && (
                <Typography variant="caption" color="text.secondary" sx={{ fontFamily: MONO_FONT_FAMILY, fontSize: '0.68rem' }}>
                  Rule: {selectedMsg.triage_reason}
                </Typography>
              )}

              <Divider />

              {/* AI Suggested Task Card */}
              {selectedMsg.suggested_task_json && selectedMsg.suggested_task_json.status === 'PENDING' && (
                <Paper
                  variant="outlined"
                  sx={{
                    p: 1.5,
                    borderRadius: '8px',
                    borderColor: theme.palette.primary.main,
                    bgcolor: alpha(theme.palette.primary.main, isDark ? 0.08 : 0.04),
                  }}
                >
                  <Stack direction="row" spacing={0.75} alignItems="center" sx={{ mb: 1 }}>
                    <Sparkles size={15} color={theme.palette.primary.main} />
                    <Typography variant="caption" fontWeight={700} color="primary">
                      AI SUGGESTED TASK (FROM WORKING-HOURS AGENT)
                    </Typography>
                  </Stack>
                  <Stack spacing={1}>
                    <TextField
                      size="small"
                      label="Task Title"
                      value={editTitle || selectedMsg.suggested_task_json.title}
                      onChange={(e) => setEditTitle(e.target.value)}
                      fullWidth
                    />
                    <Stack direction="row" spacing={1}>
                      <FormControl size="small" fullWidth>
                        <InputLabel>Priority</InputLabel>
                        <Select
                          label="Priority"
                          value={editPriority}
                          onChange={(e) => setEditPriority(e.target.value as TaskPriority)}
                        >
                          <MenuItem value="LOW">Low</MenuItem>
                          <MenuItem value="MEDIUM">Medium</MenuItem>
                          <MenuItem value="HIGH">High</MenuItem>
                          <MenuItem value="URGENT">Urgent</MenuItem>
                        </Select>
                      </FormControl>
                      <FormControl size="small" fullWidth>
                        <InputLabel>Module</InputLabel>
                        <Select
                          label="Module"
                          value={editModule}
                          onChange={(e) => setEditModule(e.target.value)}
                        >
                          <MenuItem value="task_calendar">Task Calendar</MenuItem>
                          <MenuItem value="orders">Sales / Orders</MenuItem>
                          <MenuItem value="inventory">Inventory</MenuItem>
                          <MenuItem value="purchasing">Purchasing</MenuItem>
                        </Select>
                      </FormControl>
                    </Stack>
                    <Stack direction="row" spacing={1}>
                      <Button
                        size="small"
                        variant="contained"
                        startIcon={<CheckCircle2 size={14} />}
                        disabled={approveMutation.isPending}
                        onClick={() =>
                          approveMutation.mutate({
                            id: selectedMsg.id,
                            payload: {
                              title: editTitle || selectedMsg.suggested_task_json?.title,
                              priority: editPriority,
                              module_key: editModule,
                            },
                          })
                        }
                      >
                        Approve → Task Calendar
                      </Button>
                      <Button
                        size="small"
                        color="inherit"
                        onClick={() => dismissMutation.mutate(selectedMsg.id)}
                      >
                        Dismiss
                      </Button>
                    </Stack>
                  </Stack>
                </Paper>
              )}

              {selectedMsg.suggested_task_json?.status === 'APPROVED' && (
                <Alert
                  severity="success"
                  action={
                    <Button size="small" color="inherit" onClick={() => openTab('/tasks', 'Task Calendar')}>
                      View Task
                    </Button>
                  }
                >
                  Approved and added to Task Calendar.
                </Alert>
              )}

              <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap', lineHeight: 1.65 }}>
                {selectedMsg.body_preview || selectedMsg.snippet || '(Empty message body)'}
              </Typography>
            </>
          ) : (
            <Box sx={{ m: 'auto', textAlign: 'center', color: 'text.secondary' }}>
              <Mail size={28} style={{ opacity: 0.4, marginBottom: 8 }} />
              <Typography variant="body2">Select an email to read and review AI task suggestions.</Typography>
            </Box>
          )}
        </Box>
      </Paper>

      {/* CONNECT MAIL ACCOUNT DIALOG */}
      <Dialog open={connectOpen} onClose={() => setConnectOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>Connect Email Account</DialogTitle>
        <DialogContent sx={{ pt: '8px !important' }}>
          <Tabs value={connectTab} onChange={(_, v) => setConnectTab(v)} sx={{ mb: 2 }}>
            <Tab label="Google (Gmail)" />
            <Tab label="Zoho Mail" />
            <Tab label="IMAP / App Password" />
          </Tabs>

          {connectTab === 0 && (
            <Stack spacing={2}>
              <Typography variant="body2" color="text.secondary">
                Sign in with your Google account to pull Gmail inbox messages automatically into Orbit Mail.
              </Typography>
              {!providerQuery.data?.google_oauth_configured && (
                <Alert severity="info">
                  Server env vars <code>GOOGLE_MAIL_CLIENT_ID</code> / <code>GOOGLE_MAIL_CLIENT_SECRET</code> are not set yet.
                  You can connect Gmail right now using the <strong>IMAP / App Password</strong> tab.
                </Alert>
              )}
              <Button variant="contained" onClick={() => handleOAuthSignIn('google')}>
                Sign in with Google
              </Button>
            </Stack>
          )}

          {connectTab === 1 && (
            <Stack spacing={2}>
              <Typography variant="body2" color="text.secondary">
                Sign in with Zoho Mail OAuth to pull company emails directly into Orbit Mail.
              </Typography>
              {!providerQuery.data?.zoho_oauth_configured && (
                <Alert severity="info">
                  Server env vars <code>ZOHO_MAIL_CLIENT_ID</code> / <code>ZOHO_MAIL_CLIENT_SECRET</code> are not set yet.
                  You can connect Zoho Mail right now using the <strong>IMAP / App Password</strong> tab.
                </Alert>
              )}
              <Button variant="contained" onClick={() => handleOAuthSignIn('zoho')}>
                Sign in with Zoho Mail
              </Button>
            </Stack>
          )}

          {connectTab === 2 && (
            <Stack spacing={1.5}>
              <Stack direction="row" spacing={1}>
                <Button size="small" variant="outlined" onClick={() => { setImapHost('imap.gmail.com'); setImapPort(993) }}>
                  Gmail Preset
                </Button>
                <Button size="small" variant="outlined" onClick={() => { setImapHost('imap.zoho.com'); setImapPort(993) }}>
                  Zoho Preset
                </Button>
                <Button size="small" variant="outlined" onClick={() => { setImapHost('outlook.office365.com'); setImapPort(993) }}>
                  Outlook Preset
                </Button>
              </Stack>
              <TextField size="small" label="Email Address" value={imapEmail} onChange={(e) => setImapEmail(e.target.value)} fullWidth />
              <Stack direction="row" spacing={1}>
                <TextField size="small" label="IMAP Host" value={imapHost} onChange={(e) => setImapHost(e.target.value)} fullWidth />
                <TextField size="small" label="Port" type="number" value={imapPort} onChange={(e) => setImapPort(Number(e.target.value))} sx={{ width: 110 }} />
              </Stack>
              <TextField
                size="small"
                label="App Password (stored Fernet-encrypted)"
                type="password"
                value={imapPassword}
                onChange={(e) => setImapPassword(e.target.value)}
                fullWidth
              />
              <Button
                variant="contained"
                disabled={!imapEmail.trim() || !imapPassword || imapMutation.isPending}
                onClick={() =>
                  imapMutation.mutate({
                    email_address: imapEmail.trim(),
                    imap_host: imapHost.trim(),
                    imap_port: imapPort,
                    password: imapPassword,
                  })
                }
              >
                Connect IMAP Account
              </Button>
            </Stack>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setConnectOpen(false)}>Close</Button>
        </DialogActions>
      </Dialog>

      {/* WORKING HOURS AGENT DIALOG */}
      <Dialog open={Boolean(whAccount)} onClose={() => setWhAccount(null)} maxWidth="xs" fullWidth>
        <DialogTitle>Working-Hours AI Agent</DialogTitle>
        <DialogContent sx={{ display: 'flex', flexDirection: 'column', gap: 1.5, pt: '12px !important' }}>
          <Typography variant="caption" color="text.secondary">
            Account: {whAccount?.email_address}
          </Typography>
          <Stack direction="row" justifyContent="space-between" alignItems="center">
            <Typography variant="body2">Auto-suggest tasks during working hours</Typography>
            <Switch
              checked={whDraft.auto_suggest_tasks}
              onChange={(_, c) => setWhDraft((d) => ({ ...d, auto_suggest_tasks: c }))}
            />
          </Stack>
          <Stack direction="row" spacing={1}>
            <TextField
              size="small"
              label="Start (HH:MM)"
              value={whDraft.start}
              onChange={(e) => setWhDraft((d) => ({ ...d, start: e.target.value }))}
              fullWidth
            />
            <TextField
              size="small"
              label="End (HH:MM)"
              value={whDraft.end}
              onChange={(e) => setWhDraft((d) => ({ ...d, end: e.target.value }))}
              fullWidth
            />
          </Stack>
          <TextField
            size="small"
            label="Timezone"
            value={whDraft.timezone}
            onChange={(e) => setWhDraft((d) => ({ ...d, timezone: e.target.value }))}
          />
          <Stack direction="row" spacing={0.5} flexWrap="wrap" useFlexGap>
            {ALL_DAYS.map((day) => {
              const active = whDraft.days.includes(day)
              return (
                <Chip
                  key={day}
                  size="small"
                  label={day}
                  color={active ? 'primary' : 'default'}
                  variant={active ? 'filled' : 'outlined'}
                  onClick={() =>
                    setWhDraft((d) => ({
                      ...d,
                      days: active ? d.days.filter((x) => x !== day) : [...d.days, day],
                    }))
                  }
                />
              )
            })}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setWhAccount(null)}>Cancel</Button>
          <Button
            variant="contained"
            onClick={() => whAccount && whMutation.mutate({ id: whAccount.id, wh: whDraft })}
          >
            Save Schedule
          </Button>
        </DialogActions>
      </Dialog>

      {/* FILTER RULES DRAWER */}
      <Drawer anchor="right" open={rulesOpen} onClose={() => setRulesOpen(false)} PaperProps={{ sx: { width: { xs: '100%', sm: 380 }, p: 2.5 } }}>
        <Typography variant="h6" sx={{ fontWeight: 700, mb: 0.5 }}>
          Macro Filter Rules
        </Typography>
        <Typography variant="caption" color="text.secondary" sx={{ mb: 2, display: 'block' }}>
          Override default Focus / Signal / Noise triage for specific senders or subjects.
        </Typography>

        <Stack spacing={1.25} sx={{ mb: 2.5 }}>
          <TextField size="small" label="Rule Name" value={ruleName} onChange={(e) => setRuleName(e.target.value)} />
          <TextField size="small" label="Sender contains (e.g. alibaba.com)" value={ruleSender} onChange={(e) => setRuleSender(e.target.value)} />
          <TextField size="small" label="Subject contains (e.g. [TASK-VN])" value={ruleSubject} onChange={(e) => setRuleSubject(e.target.value)} />
          <FormControl size="small" fullWidth>
            <InputLabel>Move to Bucket</InputLabel>
            <Select label="Move to Bucket" value={ruleBucket} onChange={(e) => setRuleBucket(e.target.value as TriageBucket)}>
              <MenuItem value="FOCUS">Focus</MenuItem>
              <MenuItem value="SIGNAL">Signal</MenuItem>
              <MenuItem value="NOISE">Noise</MenuItem>
            </Select>
          </FormControl>
          <Button
            variant="contained"
            disabled={!ruleName.trim() || (!ruleSender.trim() && !ruleSubject.trim())}
            onClick={() =>
              createRuleMutation.mutate({
                name: ruleName.trim(),
                match_sender: ruleSender.trim() || undefined,
                match_subject: ruleSubject.trim() || undefined,
                target_bucket: ruleBucket,
                auto_suggest_task: ruleBucket === 'FOCUS',
              })
            }
          >
            Add Filter Rule
          </Button>
        </Stack>

        <Divider sx={{ mb: 1.5 }} />
        <Stack spacing={1} sx={{ overflowY: 'auto' }}>
          {(rulesQuery.data ?? []).map((r) => (
            <Paper key={r.id} variant="outlined" sx={{ p: 1.25, borderRadius: '8px' }}>
              <Stack direction="row" justifyContent="space-between" alignItems="center">
                <Box sx={{ minWidth: 0 }}>
                  <Typography variant="body2" fontWeight={650} noWrap>
                    {r.name}
                  </Typography>
                  <Typography variant="caption" color="text.secondary">
                    {r.match_sender ? `sender: ${r.match_sender}` : ''} {r.match_subject ? `subject: ${r.match_subject}` : ''} → {r.target_bucket}
                  </Typography>
                </Box>
                <IconButton size="small" color="error" onClick={() => deleteRuleMutation.mutate(r.id)}>
                  <Trash2 size={14} />
                </IconButton>
              </Stack>
            </Paper>
          ))}
        </Stack>
      </Drawer>
    </Box>
  )
}
