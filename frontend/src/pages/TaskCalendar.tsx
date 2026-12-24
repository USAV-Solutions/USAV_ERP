import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Box,
  Button,
  Card,
  CardContent,
  Checkbox,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  Grid,
  IconButton,
  InputLabel,
  MenuItem,
  Paper,
  Select,
  Stack,
  TextField,
  Tooltip,
  Typography,
} from '@mui/material'
import { CalendarClock, ExternalLink, Mail, Plus, Trash2 } from 'lucide-react'
import {
  createTask,
  deleteTask,
  listTasks,
  TaskItem,
  TaskPriority,
  updateTask,
} from '../api/orbit'
import AutomationRulesTab from '../components/admin/AutomationRulesTab'
import { useOrbitTabs } from '../context/OrbitTabsContext'

export default function TaskCalendar() {
  const queryClient = useQueryClient()
  const { openTab } = useOrbitTabs()

  const [filter, setFilter] = useState<'ALL' | 'OPEN' | 'DONE'>('OPEN')
  const [dialogOpen, setDialogOpen] = useState(false)
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [priority, setPriority] = useState<TaskPriority>('MEDIUM')
  const [dueAt, setDueAt] = useState('')
  const [moduleKey, setModuleKey] = useState('task_calendar')

  const tasksQuery = useQuery({ queryKey: ['orbit-tasks'], queryFn: () => listTasks() })

  const createMutation = useMutation({
    mutationFn: createTask,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['orbit-tasks'] })
      queryClient.invalidateQueries({ queryKey: ['orbit-summary'] })
      setDialogOpen(false)
      setTitle('')
      setDescription('')
      setDueAt('')
    },
  })

  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: Parameters<typeof updateTask>[1] }) =>
      updateTask(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['orbit-tasks'] })
      queryClient.invalidateQueries({ queryKey: ['orbit-summary'] })
    },
  })

  const deleteMutation = useMutation({
    mutationFn: deleteTask,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['orbit-tasks'] })
      queryClient.invalidateQueries({ queryKey: ['orbit-summary'] })
    },
  })

  const filteredTasks = useMemo(() => {
    const all = tasksQuery.data ?? []
    if (filter === 'OPEN') return all.filter((t) => t.status !== 'DONE')
    if (filter === 'DONE') return all.filter((t) => t.status === 'DONE')
    return all
  }, [tasksQuery.data, filter])

  const grouped = useMemo(() => {
    const groups: Record<string, TaskItem[]> = {}
    for (const t of filteredTasks) {
      const label = t.due_at
        ? new Date(t.due_at).toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })
        : 'Unscheduled'
      groups[label] = groups[label] || []
      groups[label].push(t)
    }
    return Object.entries(groups)
  }, [filteredTasks])

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2.5 }}>
      {/* Header */}
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 1.5 }}>
        <Box>
          <Stack direction="row" spacing={1} alignItems="center">
            <CalendarClock size={20} />
            <Typography variant="h5" sx={{ fontSize: '1.25rem', fontWeight: 650 }}>
              Task Calendar
            </Typography>
          </Stack>
          <Typography variant="body2" color="text.secondary" sx={{ mt: 0.25 }}>
            Operational tasks, manual import reminders, and AI-assigned scheduled automation rules.
          </Typography>
        </Box>
        <Stack direction="row" spacing={1}>
          <Button variant="outlined" startIcon={<Mail size={15} />} onClick={() => openTab('/mail', 'Email')}>
            Open Email Inbox
          </Button>
          <Button variant="contained" startIcon={<Plus size={15} />} onClick={() => setDialogOpen(true)}>
            New Task
          </Button>
        </Stack>
      </Box>

      <Grid container spacing={2.5}>
        {/* Left: Agenda Task List */}
        <Grid item xs={12} lg={7}>
          <Paper sx={{ p: 2, borderRadius: '10px' }}>
            <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 2 }}>
              <Stack direction="row" spacing={0.75}>
                {(['OPEN', 'DONE', 'ALL'] as const).map((statusKey) => (
                  <Chip
                    key={statusKey}
                    label={statusKey}
                    size="small"
                    color={filter === statusKey ? 'primary' : 'default'}
                    variant={filter === statusKey ? 'filled' : 'outlined'}
                    onClick={() => setFilter(statusKey)}
                  />
                ))}
              </Stack>
              <Typography variant="caption" color="text.secondary">
                {filteredTasks.length} item(s)
              </Typography>
            </Stack>

            <Stack spacing={2}>
              {grouped.map(([dayLabel, items]) => (
                <Box key={dayLabel}>
                  <Typography variant="caption" sx={{ fontWeight: 700, textTransform: 'uppercase', color: 'text.secondary', letterSpacing: '0.06em' }}>
                    {dayLabel}
                  </Typography>
                  <Stack spacing={1} sx={{ mt: 0.75 }}>
                    {items.map((task) => {
                      const done = task.status === 'DONE'
                      return (
                        <Card key={task.id} variant="outlined">
                          <CardContent sx={{ p: 1.25, '&:last-child': { pb: 1.25 }, display: 'flex', alignItems: 'flex-start', gap: 1 }}>
                            <Checkbox
                              size="small"
                              checked={done}
                              onChange={(_, checked) =>
                                updateMutation.mutate({
                                  id: task.id,
                                  payload: { status: checked ? 'DONE' : 'TODO' },
                                })
                              }
                            />
                            <Box sx={{ flex: 1, minWidth: 0 }}>
                              <Stack direction="row" spacing={0.75} alignItems="center" flexWrap="wrap" useFlexGap>
                                <Typography
                                  variant="body2"
                                  sx={{
                                    fontWeight: 600,
                                    textDecoration: done ? 'line-through' : 'none',
                                    color: done ? 'text.secondary' : 'text.primary',
                                  }}
                                >
                                  {task.title}
                                </Typography>
                                <Chip
                                  size="small"
                                  label={task.priority}
                                  color={task.priority === 'HIGH' || task.priority === 'URGENT' ? 'error' : 'default'}
                                  variant="outlined"
                                />
                                {task.source_type === 'AUTOMATION_RULE' && (
                                  <Chip size="small" label="AUTO-RULE" color="warning" variant="outlined" />
                                )}
                                {task.source_type === 'AGENT' && (
                                  <Chip size="small" label="AI AGENT" color="primary" variant="outlined" />
                                )}
                              </Stack>
                              {task.description && (
                                <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 0.35 }}>
                                  {task.description}
                                </Typography>
                              )}
                            </Box>
                            <Stack direction="row" spacing={0.25}>
                              {task.action_url && (
                                <Tooltip title="Open linked view in Orbit tab">
                                  <IconButton size="small" onClick={() => openTab(task.action_url!)}>
                                    <ExternalLink size={14} />
                                  </IconButton>
                                </Tooltip>
                              )}
                              <Tooltip title="Delete task">
                                <IconButton size="small" color="error" onClick={() => deleteMutation.mutate(task.id)}>
                                  <Trash2 size={14} />
                                </IconButton>
                              </Tooltip>
                            </Stack>
                          </CardContent>
                        </Card>
                      )
                    })}
                  </Stack>
                </Box>
              ))}

              {grouped.length === 0 && (
                <Typography variant="body2" color="text.secondary" sx={{ py: 3, textAlign: 'center' }}>
                  No tasks match this filter. Create one manually or assign an AI scheduled automation rule on the right.
                </Typography>
              )}
            </Stack>
          </Paper>
        </Grid>

        {/* Right: AI Scheduled Automation Rules */}
        <Grid item xs={12} lg={5}>
          <AutomationRulesTab compact />
        </Grid>
      </Grid>

      {/* New Task Dialog */}
      <Dialog open={dialogOpen} onClose={() => setDialogOpen(false)} maxWidth="xs" fullWidth>
        <DialogTitle>New Task</DialogTitle>
        <DialogContent sx={{ display: 'flex', flexDirection: 'column', gap: 1.75, pt: '12px !important' }}>
          <TextField
            size="small"
            label="Task Title"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            required
            autoFocus
          />
          <TextField
            size="small"
            label="Description"
            multiline
            minRows={2}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
          <FormControl size="small" fullWidth>
            <InputLabel>Priority</InputLabel>
            <Select label="Priority" value={priority} onChange={(e) => setPriority(e.target.value as TaskPriority)}>
              <MenuItem value="LOW">Low</MenuItem>
              <MenuItem value="MEDIUM">Medium</MenuItem>
              <MenuItem value="HIGH">High</MenuItem>
              <MenuItem value="URGENT">Urgent</MenuItem>
            </Select>
          </FormControl>
          <FormControl size="small" fullWidth>
            <InputLabel>Module</InputLabel>
            <Select label="Module" value={moduleKey} onChange={(e) => setModuleKey(e.target.value)}>
              <MenuItem value="task_calendar">Task Calendar</MenuItem>
              <MenuItem value="inventory">Inventory</MenuItem>
              <MenuItem value="orders">Sales / Orders</MenuItem>
              <MenuItem value="purchasing">Purchasing / Receiving</MenuItem>
            </Select>
          </FormControl>
          <TextField
            size="small"
            label="Due Date & Time"
            type="datetime-local"
            value={dueAt}
            onChange={(e) => setDueAt(e.target.value)}
            InputLabelProps={{ shrink: true }}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setDialogOpen(false)}>Cancel</Button>
          <Button
            variant="contained"
            disabled={!title.trim() || createMutation.isPending}
            onClick={() =>
              createMutation.mutate({
                title: title.trim(),
                description: description.trim() || undefined,
                priority,
                module_key: moduleKey,
                due_at: dueAt ? new Date(dueAt).toISOString() : null,
              })
            }
          >
            Create Task
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  )
}
