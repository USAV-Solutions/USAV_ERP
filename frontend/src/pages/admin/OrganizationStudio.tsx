import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Alert,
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
  Divider,
  FormControl,
  FormControlLabel,
  Grid,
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
  Building2,
  ShieldCheck,
  Blocks,
  Plug,
  Clock,
  Plus,
  Trash2,
  UserPlus,
  Pencil,
} from 'lucide-react'
import ConnectorHubTab from '../../components/admin/ConnectorHubTab'
import AutomationRulesTab from '../../components/admin/AutomationRulesTab'
import {
  createDepartment,
  createDepartmentUser,
  createRole,
  deleteDepartment,
  deleteRole,
  DynamicRole,
  listDepartments,
  listModules,
  listPermissions,
  listRoles,
  ModuleConfigItem,
  updateDepartment,
  updateModuleConfig,
  updateRole,
} from '../../api/organization'
import { useAuth } from '../../hooks/useAuth'
import { MONO_FONT_FAMILY } from '../../theme'

export default function OrganizationStudio() {
  const theme = useTheme()
  const isDark = theme.palette.mode === 'dark'
  const queryClient = useQueryClient()
  const { workspace, refreshWorkspace } = useAuth()
  const [searchParams, setSearchParams] = useSearchParams()
  const tabParamMap: Record<string, number> = {
    departments: 0,
    roles: 1,
    modules: 2,
    connectors: 3,
    automations: 4,
  }
  const initialTab = tabParamMap[searchParams.get('tab') || ''] ?? 0
  const [tab, setTab] = useState(initialTab)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [successMsg, setSuccessMsg] = useState<string | null>(null)

  useEffect(() => {
    const param = searchParams.get('tab')
    if (param && param in tabParamMap) {
      setTab(tabParamMap[param])
    }
  }, [searchParams])

  // Department dialog state
  const [deptDialogOpen, setDeptDialogOpen] = useState(false)
  const [deptName, setDeptName] = useState('')
  const [deptDesc, setDeptDesc] = useState('')

  // Add staff to department dialog
  const [staffDeptId, setStaffDeptId] = useState<number | null>(null)
  const [staffUsername, setStaffUsername] = useState('')
  const [staffPassword, setStaffPassword] = useState('')
  const [staffFullName, setStaffFullName] = useState('')
  const [staffRoleId, setStaffRoleId] = useState<number | ''>('')

  // Role dialog state
  const [roleDialogOpen, setRoleDialogOpen] = useState(false)
  const [editingRole, setEditingRole] = useState<DynamicRole | null>(null)
  const [roleName, setRoleName] = useState('')
  const [roleDesc, setRoleDesc] = useState('')
  const [roleDeptId, setRoleDeptId] = useState<number | ''>('')
  const [roleCanManageDept, setRoleCanManageDept] = useState(false)
  const [rolePerms, setRolePerms] = useState<string[]>([])

  // Module config JSON editor dialog
  const [editingModule, setEditingModule] = useState<ModuleConfigItem | null>(null)
  const [moduleConfigText, setModuleConfigText] = useState('{}')

  const departmentsQuery = useQuery({ queryKey: ['org-departments'], queryFn: listDepartments })
  const rolesQuery = useQuery({ queryKey: ['org-roles'], queryFn: listRoles })
  const permissionsQuery = useQuery({ queryKey: ['org-permissions'], queryFn: listPermissions })
  const modulesQuery = useQuery({ queryKey: ['org-modules'], queryFn: listModules })

  const permsByModule = useMemo(() => {
    const map = new Map<string, typeof permissionsQuery.data>()
    for (const p of permissionsQuery.data ?? []) {
      const list = map.get(p.module_key) ?? []
      list.push(p)
      map.set(p.module_key, list)
    }
    return Array.from(map.entries())
  }, [permissionsQuery.data])

  const createDeptMutation = useMutation({
    mutationFn: createDepartment,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['org-departments'] })
      setDeptDialogOpen(false)
      setDeptName('')
      setDeptDesc('')
      setSuccessMsg('Department created.')
    },
    onError: (err: any) => setErrorMsg(err.response?.data?.detail || 'Failed to create department'),
  })

  const toggleDeptMutation = useMutation({
    mutationFn: ({ id, is_active }: { id: number; is_active: boolean }) =>
      updateDepartment(id, { is_active }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['org-departments'] }),
  })

  const deleteDeptMutation = useMutation({
    mutationFn: deleteDepartment,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['org-departments'] })
      setSuccessMsg('Department removed.')
    },
    onError: (err: any) => setErrorMsg(err.response?.data?.detail || 'Failed to delete department'),
  })

  const createStaffMutation = useMutation({
    mutationFn: ({ departmentId, payload }: { departmentId: number; payload: Parameters<typeof createDepartmentUser>[1] }) =>
      createDepartmentUser(departmentId, payload),
    onSuccess: () => {
      setStaffDeptId(null)
      setStaffUsername('')
      setStaffPassword('')
      setStaffFullName('')
      setStaffRoleId('')
      setSuccessMsg('Staff account created and assigned to department.')
    },
    onError: (err: any) => setErrorMsg(err.response?.data?.detail || 'Failed to create staff account'),
  })

  const saveRoleMutation = useMutation({
    mutationFn: async () => {
      if (editingRole) {
        return updateRole(editingRole.id, {
          name: roleName,
          description: roleDesc || undefined,
          department_id: roleDeptId === '' ? null : Number(roleDeptId),
          can_manage_department_users: roleCanManageDept,
          permission_keys: rolePerms,
        })
      }
      return createRole({
        name: roleName,
        description: roleDesc || undefined,
        department_id: roleDeptId === '' ? null : Number(roleDeptId),
        can_manage_department_users: roleCanManageDept,
        permission_keys: rolePerms,
      })
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['org-roles'] })
      setRoleDialogOpen(false)
      setEditingRole(null)
      setSuccessMsg(editingRole ? 'Role updated.' : 'Custom role created.')
      void refreshWorkspace()
    },
    onError: (err: any) => setErrorMsg(err.response?.data?.detail || 'Failed to save role'),
  })

  const deleteRoleMutation = useMutation({
    mutationFn: deleteRole,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['org-roles'] })
      setSuccessMsg('Role deleted.')
    },
    onError: (err: any) => setErrorMsg(err.response?.data?.detail || 'Failed to delete role'),
  })

  const updateModuleMutation = useMutation({
    mutationFn: ({ moduleKey, payload }: { moduleKey: string; payload: { is_enabled?: boolean; config_json?: Record<string, unknown> } }) =>
      updateModuleConfig(moduleKey, payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['org-modules'] })
      await refreshWorkspace()
      setEditingModule(null)
      setSuccessMsg('Module configuration updated.')
    },
    onError: (err: any) => setErrorMsg(err.response?.data?.detail || 'Failed to update module'),
  })

  const openCreateRole = () => {
    setEditingRole(null)
    setRoleName('')
    setRoleDesc('')
    setRoleDeptId('')
    setRoleCanManageDept(false)
    setRolePerms(['dashboard.view'])
    setRoleDialogOpen(true)
  }

  const openEditRole = (role: DynamicRole) => {
    setEditingRole(role)
    setRoleName(role.name)
    setRoleDesc(role.description ?? '')
    setRoleDeptId(role.department_id ?? '')
    setRoleCanManageDept(role.can_manage_department_users)
    setRolePerms(role.permissions)
    setRoleDialogOpen(true)
  }

  const togglePermission = (key: string) => {
    setRolePerms((prev) => (prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]))
  }

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2.5 }}>
      {/* Header */}
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 1.5 }}>
        <Box>
          <Typography variant="h5" sx={{ fontSize: '1.25rem', fontWeight: 650 }}>
            Organization Studio
          </Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mt: 0.35 }}>
            {workspace?.organization.name ?? 'USAV Solutions'} · Define departments, dynamic roles, and fine-tune active ERP modules.
          </Typography>
        </Box>
        {tab === 0 && (
          <Button variant="contained" startIcon={<Plus size={15} />} onClick={() => setDeptDialogOpen(true)}>
            New Department
          </Button>
        )}
        {tab === 1 && (
          <Button variant="contained" startIcon={<Plus size={15} />} onClick={openCreateRole}>
            New Custom Role
          </Button>
        )}
      </Box>

      {errorMsg && (
        <Alert severity="error" onClose={() => setErrorMsg(null)} sx={{ borderRadius: '8px' }}>
          {errorMsg}
        </Alert>
      )}
      {successMsg && (
        <Alert severity="success" onClose={() => setSuccessMsg(null)} sx={{ borderRadius: '8px' }}>
          {successMsg}
        </Alert>
      )}

      {/* Navigation Tabs */}
      <Box sx={{ borderBottom: `1px solid ${theme.palette.divider}` }}>
        <Tabs
          value={tab}
          onChange={(_, v) => {
            setTab(v)
            const keys = ['departments', 'roles', 'modules', 'connectors', 'automations']
            setSearchParams({ tab: keys[v] || 'departments' }, { replace: true })
          }}
          variant="scrollable"
          scrollButtons="auto"
        >
          <Tab icon={<Building2 size={15} />} iconPosition="start" label={`Departments (${departmentsQuery.data?.length ?? 0})`} />
          <Tab icon={<ShieldCheck size={15} />} iconPosition="start" label={`Roles & Permissions (${rolesQuery.data?.length ?? 0})`} />
          <Tab icon={<Blocks size={15} />} iconPosition="start" label={`Modules (${modulesQuery.data?.filter((m) => m.is_enabled).length ?? 0}/${modulesQuery.data?.length ?? 0})`} />
          <Tab icon={<Plug size={15} />} iconPosition="start" label="API & Connectors" />
          <Tab icon={<Clock size={15} />} iconPosition="start" label="Automations" />
        </Tabs>
      </Box>

      {/* TAB 0: DEPARTMENTS */}
      {tab === 0 && (
        <Grid container spacing={2}>
          {(departmentsQuery.data ?? []).map((dept) => (
            <Grid item xs={12} md={6} lg={4} key={dept.id}>
              <Card sx={{ height: '100%' }}>
                <CardContent sx={{ display: 'flex', flexDirection: 'column', gap: 1.5, height: '100%' }}>
                  <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 1 }}>
                    <Box sx={{ minWidth: 0 }}>
                      <Typography variant="subtitle1" sx={{ fontWeight: 650, color: 'text.primary' }} noWrap>
                        {dept.name}
                      </Typography>
                      <Typography
                        variant="caption"
                        sx={{ fontFamily: MONO_FONT_FAMILY, color: 'text.secondary' }}
                      >
                        /{dept.slug}
                      </Typography>
                    </Box>
                    <Switch
                      size="small"
                      checked={dept.is_active}
                      onChange={(_, checked) => toggleDeptMutation.mutate({ id: dept.id, is_active: checked })}
                    />
                  </Box>

                  <Typography variant="body2" color="text.secondary" sx={{ flex: 1 }}>
                    {dept.description || 'No description provided.'}
                  </Typography>

                  <Divider />

                  <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <Button
                      size="small"
                      variant="outlined"
                      startIcon={<UserPlus size={14} />}
                      onClick={() => setStaffDeptId(dept.id)}
                    >
                      Add Staff
                    </Button>
                    <Tooltip title="Delete department">
                      <IconButton
                        size="small"
                        color="error"
                        onClick={() => deleteDeptMutation.mutate(dept.id)}
                      >
                        <Trash2 size={15} />
                      </IconButton>
                    </Tooltip>
                  </Box>
                </CardContent>
              </Card>
            </Grid>
          ))}
        </Grid>
      )}

      {/* TAB 1: ROLES & PERMISSIONS */}
      {tab === 1 && (
        <Grid container spacing={2}>
          {(rolesQuery.data ?? []).map((role) => (
            <Grid item xs={12} md={6} key={role.id}>
              <Card sx={{ height: '100%' }}>
                <CardContent sx={{ display: 'flex', flexDirection: 'column', gap: 1.5 }}>
                  <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 1 }}>
                    <Box>
                      <Stack direction="row" spacing={1} alignItems="center">
                        <Typography variant="subtitle1" sx={{ fontWeight: 650, color: 'text.primary' }}>
                          {role.name}
                        </Typography>
                        {role.is_system && <Chip size="small" label="System" color="primary" />}
                        {role.can_manage_department_users && (
                          <Chip size="small" label="Dept Manager" color="success" />
                        )}
                      </Stack>
                      <Typography variant="caption" color="text.secondary">
                        {role.description || 'Custom workspace role'}
                      </Typography>
                    </Box>

                    <Stack direction="row" spacing={0.5}>
                      <Tooltip title="Edit role & permissions">
                        <IconButton size="small" onClick={() => openEditRole(role)}>
                          <Pencil size={14} />
                        </IconButton>
                      </Tooltip>
                      {!role.is_system && (
                        <Tooltip title="Delete custom role">
                          <IconButton size="small" color="error" onClick={() => deleteRoleMutation.mutate(role.id)}>
                            <Trash2 size={14} />
                          </IconButton>
                        </Tooltip>
                      )}
                    </Stack>
                  </Box>

                  <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.6 }}>
                    {role.permissions.map((perm) => (
                      <Chip
                        key={perm}
                        size="small"
                        label={perm}
                        sx={{
                          fontFamily: MONO_FONT_FAMILY,
                          fontSize: '0.69rem',
                          backgroundColor: alpha(theme.palette.primary.main, isDark ? 0.14 : 0.07),
                        }}
                      />
                    ))}
                    {role.permissions.length === 0 && (
                      <Typography variant="caption" color="text.secondary">
                        No permissions assigned
                      </Typography>
                    )}
                  </Box>
                </CardContent>
              </Card>
            </Grid>
          ))}
        </Grid>
      )}

      {/* TAB 2: MODULES & FINE-TUNING */}
      {tab === 2 && (
        <Grid container spacing={2}>
          {(modulesQuery.data ?? []).map((mod) => (
            <Grid item xs={12} md={6} key={mod.module_key}>
              <Paper sx={{ p: 2.25, borderRadius: '10px', display: 'flex', flexDirection: 'column', gap: 1.25 }}>
                <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 1 }}>
                  <Box>
                    <Stack direction="row" spacing={1} alignItems="center">
                      <Typography variant="subtitle2" sx={{ fontWeight: 650, fontSize: '0.92rem' }}>
                        {mod.name}
                      </Typography>
                      <Chip size="small" label={mod.section} />
                    </Stack>
                    <Typography variant="body2" color="text.secondary" sx={{ mt: 0.35 }}>
                      {mod.description}
                    </Typography>
                  </Box>
                  <Switch
                    checked={mod.is_enabled}
                    disabled={mod.module_key === 'admin'}
                    onChange={(_, checked) =>
                      updateModuleMutation.mutate({
                        moduleKey: mod.module_key,
                        payload: { is_enabled: checked },
                      })
                    }
                  />
                </Box>

                <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', pt: 0.5 }}>
                  <Typography variant="caption" sx={{ fontFamily: MONO_FONT_FAMILY, color: 'text.secondary' }}>
                    {Object.keys(mod.config_json).length > 0
                      ? JSON.stringify(mod.config_json)
                      : 'Default settings'}
                  </Typography>
                  <Button
                    size="small"
                    variant="outlined"
                    onClick={() => {
                      setEditingModule(mod)
                      setModuleConfigText(JSON.stringify(mod.config_json, null, 2))
                    }}
                  >
                    Fine-Tune
                  </Button>
                </Box>
              </Paper>
            </Grid>
          ))}
        </Grid>
      )}

      {/* TAB 3: API & CONNECTORS */}
      {tab === 3 && <ConnectorHubTab />}

      {/* TAB 4: AUTOMATIONS */}
      {tab === 4 && <AutomationRulesTab />}

      {/* DIALOG: CREATE DEPARTMENT */}
      <Dialog open={deptDialogOpen} onClose={() => setDeptDialogOpen(false)} maxWidth="xs" fullWidth>
        <DialogTitle>New Department</DialogTitle>
        <DialogContent sx={{ display: 'flex', flexDirection: 'column', gap: 2, pt: '12px !important' }}>
          <TextField
            size="small"
            label="Department Name"
            value={deptName}
            onChange={(e) => setDeptName(e.target.value)}
            required
            autoFocus
          />
          <TextField
            size="small"
            label="Description"
            multiline
            minRows={2}
            value={deptDesc}
            onChange={(e) => setDeptDesc(e.target.value)}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setDeptDialogOpen(false)}>Cancel</Button>
          <Button
            variant="contained"
            disabled={!deptName.trim() || createDeptMutation.isPending}
            onClick={() => createDeptMutation.mutate({ name: deptName.trim(), description: deptDesc.trim() || undefined })}
          >
            Create
          </Button>
        </DialogActions>
      </Dialog>

      {/* DIALOG: ADD STAFF TO DEPARTMENT */}
      <Dialog open={staffDeptId !== null} onClose={() => setStaffDeptId(null)} maxWidth="xs" fullWidth>
        <DialogTitle>Add Staff to Department</DialogTitle>
        <DialogContent sx={{ display: 'flex', flexDirection: 'column', gap: 1.75, pt: '12px !important' }}>
          <TextField
            size="small"
            label="Username"
            value={staffUsername}
            onChange={(e) => setStaffUsername(e.target.value)}
            required
          />
          <TextField
            size="small"
            label="Temporary Password (min 8 chars)"
            type="password"
            value={staffPassword}
            onChange={(e) => setStaffPassword(e.target.value)}
            required
          />
          <TextField
            size="small"
            label="Full Name"
            value={staffFullName}
            onChange={(e) => setStaffFullName(e.target.value)}
          />
          <FormControl size="small" fullWidth>
            <InputLabel>Dynamic Role</InputLabel>
            <Select
              label="Dynamic Role"
              value={staffRoleId}
              onChange={(e) => setStaffRoleId(e.target.value as number | '')}
            >
              <MenuItem value="">Default Warehouse Operator</MenuItem>
              {(rolesQuery.data ?? []).map((r) => (
                <MenuItem key={r.id} value={r.id}>
                  {r.name}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setStaffDeptId(null)}>Cancel</Button>
          <Button
            variant="contained"
            disabled={!staffUsername.trim() || staffPassword.length < 8 || createStaffMutation.isPending}
            onClick={() =>
              staffDeptId &&
              createStaffMutation.mutate({
                departmentId: staffDeptId,
                payload: {
                  username: staffUsername.trim(),
                  password: staffPassword,
                  full_name: staffFullName.trim() || undefined,
                  custom_role_id: staffRoleId === '' ? null : Number(staffRoleId),
                },
              })
            }
          >
            Create Account
          </Button>
        </DialogActions>
      </Dialog>

      {/* DIALOG: CREATE / EDIT ROLE */}
      <Dialog open={roleDialogOpen} onClose={() => setRoleDialogOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>{editingRole ? `Edit Role: ${editingRole.name}` : 'Create Custom Role'}</DialogTitle>
        <DialogContent sx={{ display: 'flex', flexDirection: 'column', gap: 2, pt: '12px !important' }}>
          <TextField
            size="small"
            label="Role Name"
            value={roleName}
            onChange={(e) => setRoleName(e.target.value)}
            required
          />
          <TextField
            size="small"
            label="Description"
            value={roleDesc}
            onChange={(e) => setRoleDesc(e.target.value)}
          />
          <FormControl size="small" fullWidth>
            <InputLabel>Department Scope (Optional)</InputLabel>
            <Select
              label="Department Scope (Optional)"
              value={roleDeptId}
              onChange={(e) => setRoleDeptId(e.target.value as number | '')}
            >
              <MenuItem value="">Organization-Wide</MenuItem>
              {(departmentsQuery.data ?? []).map((d) => (
                <MenuItem key={d.id} value={d.id}>
                  {d.name}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
          <FormControlLabel
            control={
              <Switch
                checked={roleCanManageDept}
                onChange={(_, checked) => setRoleCanManageDept(checked)}
              />
            }
            label="Allow managing staff accounts in assigned department (Manager Delegation)"
          />

          <Divider />
          <Typography variant="subtitle2">Permissions</Typography>
          <Stack spacing={1.5} sx={{ maxHeight: 280, overflowY: 'auto', pr: 0.5 }}>
            {permsByModule.map(([modKey, perms]) => (
              <Box key={modKey}>
                <Typography
                  variant="caption"
                  sx={{ fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.06em', color: 'text.secondary' }}
                >
                  {modKey}
                </Typography>
                <Box sx={{ display: 'flex', flexDirection: 'column', pl: 0.5 }}>
                  {(perms ?? []).map((p) => (
                    <FormControlLabel
                      key={p.key}
                      control={
                        <Checkbox
                          size="small"
                          checked={rolePerms.includes(p.key)}
                          onChange={() => togglePermission(p.key)}
                        />
                      }
                      label={
                        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                          <Typography variant="body2" sx={{ fontFamily: MONO_FONT_FAMILY, fontSize: '0.76rem' }}>
                            {p.key}
                          </Typography>
                          <Typography variant="caption" color="text.secondary">
                            {p.description}
                          </Typography>
                        </Box>
                      }
                    />
                  ))}
                </Box>
              </Box>
            ))}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setRoleDialogOpen(false)}>Cancel</Button>
          <Button
            variant="contained"
            disabled={!roleName.trim() || saveRoleMutation.isPending}
            onClick={() => saveRoleMutation.mutate()}
          >
            Save Role
          </Button>
        </DialogActions>
      </Dialog>

      {/* DIALOG: FINE-TUNE MODULE CONFIG */}
      <Dialog open={Boolean(editingModule)} onClose={() => setEditingModule(null)} maxWidth="sm" fullWidth>
        <DialogTitle>Fine-Tune Module: {editingModule?.name}</DialogTitle>
        <DialogContent sx={{ pt: '12px !important' }}>
          <TextField
            fullWidth
            multiline
            minRows={6}
            value={moduleConfigText}
            onChange={(e) => setModuleConfigText(e.target.value)}
            InputProps={{ sx: { fontFamily: MONO_FONT_FAMILY, fontSize: '0.8rem' } }}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setEditingModule(null)}>Cancel</Button>
          <Button
            variant="contained"
            onClick={() => {
              if (!editingModule) return
              try {
                const parsed = JSON.parse(moduleConfigText)
                updateModuleMutation.mutate({
                  moduleKey: editingModule.module_key,
                  payload: { config_json: parsed },
                })
              } catch {
                setErrorMsg('Invalid JSON format in module configuration.')
              }
            }}
          >
            Save Config
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  )
}
