import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Divider,
  IconButton,
  Paper,
  Stack,
  Switch,
  TextField,
  Tooltip,
  Typography,
} from '@mui/material'
import { Clock, Play, Sparkles, Trash2 } from 'lucide-react'
import {
  AgentDraftRuleResponse,
  createAutomationRule,
  deleteAutomationRule,
  draftAutomationRuleWithAgent,
  listAutomationRules,
  runAutomationRuleNow,
  updateAutomationRule,
} from '../../api/orbit'
import { MONO_FONT_FAMILY } from '../../theme'

export default function AutomationRulesTab({ compact = false }: { compact?: boolean }) {
  const queryClient = useQueryClient()
  const [prompt, setPrompt] = useState('')
  const [draftResult, setDraftResult] = useState<AgentDraftRuleResponse | null>(null)
  const [notice, setNotice] = useState<{ severity: 'success' | 'warning' | 'error'; text: string } | null>(null)

  const rulesQuery = useQuery({ queryKey: ['orbit-automations'], queryFn: listAutomationRules })

  const draftMutation = useMutation({
    mutationFn: () =>
      draftAutomationRuleWithAgent({
        prompt: prompt.trim(),
        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'America/Los_Angeles',
      }),
    onSuccess: (res) => {
      setDraftResult(res)
      setNotice(null)
    },
    onError: () => setNotice({ severity: 'error', text: 'Failed to draft automation rule.' }),
  })

  const createMutation = useMutation({
    mutationFn: createAutomationRule,
    onSuccess: (rule) => {
      queryClient.invalidateQueries({ queryKey: ['orbit-automations'] })
      queryClient.invalidateQueries({ queryKey: ['orbit-summary'] })
      setDraftResult(null)
      setPrompt('')
      setNotice({
        severity: 'success',
        text: `Activated '${rule.name}' (${rule.schedule_time} · ${rule.effective_mode}).`,
      })
    },
    onError: () => setNotice({ severity: 'error', text: 'Could not save automation rule.' }),
  })

  const toggleMutation = useMutation({
    mutationFn: ({ id, is_enabled }: { id: number; is_enabled: boolean }) =>
      updateAutomationRule(id, { is_enabled }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['orbit-automations'] })
      queryClient.invalidateQueries({ queryKey: ['orbit-summary'] })
    },
  })

  const runMutation = useMutation({
    mutationFn: runAutomationRuleNow,
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['orbit-automations'] })
      queryClient.invalidateQueries({ queryKey: ['orbit-tasks'] })
      queryClient.invalidateQueries({ queryKey: ['orbit-import-jobs'] })
      queryClient.invalidateQueries({ queryKey: ['orbit-summary'] })
      setNotice({
        severity: res.status === 'NEEDS_MANUAL_ACTION' ? 'warning' : 'success',
        text: `[${res.execution_mode}] ${res.summary}`,
      })
    },
    onError: () => setNotice({ severity: 'error', text: 'Rule execution failed.' }),
  })

  const deleteMutation = useMutation({
    mutationFn: deleteAutomationRule,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['orbit-automations'] })
      queryClient.invalidateQueries({ queryKey: ['orbit-summary'] })
    },
  })

  return (
    <Stack spacing={2}>
      {/* AI Rule Drafter */}
      <Paper sx={{ p: 2, borderRadius: '10px' }}>
        <Stack direction="row" spacing={1} alignItems="center" sx={{ mb: 1 }}>
          <Sparkles size={17} />
          <Typography variant="subtitle1" sx={{ fontWeight: 650 }}>
            Assign AI Scheduled Automation
          </Typography>
        </Stack>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
          Describe when and what should run in plain English. For Non-API apps, Orbit schedules watch-folder/sheet imports or Task Calendar reminders — and auto-upgrades once you connect the API later.
        </Typography>

        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.25}>
          <TextField
            size="small"
            fullWidth
            placeholder="e.g. Every weekday at 8:30 AM, import ShipStation CSV or remind Operations"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && prompt.trim().length >= 3) draftMutation.mutate()
            }}
          />
          <Button
            variant="contained"
            startIcon={<Sparkles size={14} />}
            disabled={prompt.trim().length < 3 || draftMutation.isPending}
            onClick={() => draftMutation.mutate()}
            sx={{ whiteSpace: 'nowrap', flexShrink: 0 }}
          >
            {draftMutation.isPending ? 'Drafting...' : 'Draft Rule'}
          </Button>
        </Stack>

        {draftResult && (
          <Box sx={{ mt: 2, p: 1.75, borderRadius: '8px', border: '1px solid', borderColor: 'primary.main' }}>
            <Stack direction="row" justifyContent="space-between" alignItems="center" flexWrap="wrap" gap={1} sx={{ mb: 1 }}>
              <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
                {draftResult.draft.name}
              </Typography>
              <Stack direction="row" spacing={0.75}>
                <Chip size="small" label={`${draftResult.draft.schedule_time} · ${draftResult.draft.schedule_days.join(',')}`} />
                <Chip size="small" label={draftResult.draft.non_api_action_type} color="warning" variant="outlined" />
                {draftResult.matched_provider_key && (
                  <Chip size="small" label={`Link: ${draftResult.matched_provider_key}`} color="primary" variant="outlined" />
                )}
              </Stack>
            </Stack>
            <Typography variant="caption" display="block" color="text.secondary" sx={{ mb: 0.5 }}>
              <strong>Today (Non-API):</strong> {draftResult.non_api_explanation}
            </Typography>
            <Typography variant="caption" display="block" color="success.main" sx={{ mb: 1.5 }}>
              <strong>Auto-API Upgrade:</strong> {draftResult.api_upgrade_explanation}
            </Typography>
            <Stack direction="row" spacing={1}>
              <Button
                size="small"
                variant="contained"
                onClick={() => createMutation.mutate(draftResult.draft)}
                disabled={createMutation.isPending}
              >
                Approve & Activate Rule
              </Button>
              <Button size="small" onClick={() => setDraftResult(null)}>
                Dismiss
              </Button>
            </Stack>
          </Box>
        )}
      </Paper>

      {notice && (
        <Alert severity={notice.severity} onClose={() => setNotice(null)} sx={{ borderRadius: '8px' }}>
          {notice.text}
        </Alert>
      )}

      {/* Active Rules List */}
      <Stack spacing={1.25}>
        {(rulesQuery.data ?? []).map((rule) => (
          <Card key={rule.id}>
            <CardContent sx={{ p: compact ? 1.5 : 2, '&:last-child': { pb: compact ? 1.5 : 2 } }}>
              <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 1 }}>
                <Box sx={{ minWidth: 0 }}>
                  <Stack direction="row" spacing={0.75} alignItems="center" flexWrap="wrap" useFlexGap>
                    <Typography variant="subtitle2" sx={{ fontWeight: 650 }}>
                      {rule.name}
                    </Typography>
                    <Chip
                      size="small"
                      label={rule.effective_mode === 'API_AUTO' ? 'API-AUTO' : 'NON-API'}
                      color={rule.effective_mode === 'API_AUTO' ? 'success' : 'warning'}
                      variant="outlined"
                    />
                    {rule.created_by_agent && <Chip size="small" label="AI AGENT" color="primary" variant="outlined" />}
                  </Stack>
                  <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 0.5 }} flexWrap="wrap">
                    <Stack direction="row" spacing={0.4} alignItems="center">
                      <Clock size={12} />
                      <Typography variant="caption" sx={{ fontFamily: MONO_FONT_FAMILY }}>
                        {rule.schedule_time || 'Manual'} · {(rule.schedule_days ?? []).join(', ') || 'DAILY'}
                      </Typography>
                    </Stack>
                    <Typography variant="caption" color="text.secondary">
                      Action: {rule.effective_mode === 'API_AUTO' ? rule.api_action_type : rule.non_api_action_type}
                    </Typography>
                    {rule.connector_provider_key && (
                      <Typography variant="caption" color="text.secondary">
                        Connector: {rule.connector_provider_key} ({rule.connector_mode})
                      </Typography>
                    )}
                  </Stack>
                </Box>

                <Stack direction="row" spacing={0.5} alignItems="center" sx={{ flexShrink: 0 }}>
                  <Tooltip title="Run now">
                    <IconButton
                      size="small"
                      color="primary"
                      disabled={runMutation.isPending}
                      onClick={() => runMutation.mutate(rule.id)}
                    >
                      <Play size={15} />
                    </IconButton>
                  </Tooltip>
                  <Switch
                    size="small"
                    checked={rule.is_enabled}
                    onChange={(_, checked) => toggleMutation.mutate({ id: rule.id, is_enabled: checked })}
                  />
                  <Tooltip title="Delete rule">
                    <IconButton size="small" color="error" onClick={() => deleteMutation.mutate(rule.id)}>
                      <Trash2 size={14} />
                    </IconButton>
                  </Tooltip>
                </Stack>
              </Box>

              {rule.last_run_summary && (
                <>
                  <Divider sx={{ my: 1 }} />
                  <Typography variant="caption" color="text.secondary">
                    Last run ({rule.last_run_status}): {rule.last_run_summary}
                  </Typography>
                </>
              )}
            </CardContent>
          </Card>
        ))}

        {!rulesQuery.data?.length && (
          <Paper sx={{ p: 3, textAlign: 'center', borderRadius: '10px' }}>
            <Typography variant="body2" color="text.secondary">
              No scheduled automation rules yet. Use the AI drafter above to create one!
            </Typography>
          </Paper>
        )}
      </Stack>
    </Stack>
  )
}
