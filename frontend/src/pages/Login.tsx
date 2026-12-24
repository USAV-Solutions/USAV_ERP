import { useEffect, useState } from 'react'
import axios from 'axios'
import {
  Box,
  Card,
  CardContent,
  TextField,
  Button,
  Typography,
  Alert,
  CircularProgress,
  Divider,
  FormControl,
  FormControlLabel,
  IconButton,
  InputLabel,
  MenuItem,
  Select,
  Stack,
  Switch,
  Tab,
  Tabs,
  Tooltip,
  alpha,
  useTheme,
} from '@mui/material'
import { Sun, Moon, ArrowRight, Mail, UserPlus } from 'lucide-react'
import { useAuth } from '../hooks/useAuth'
import { useNavigate } from 'react-router-dom'
import { useColorMode } from '../context/ColorModeContext'
import SeaTalkLoginButton from '../components/common/SeaTalkLoginButton'

interface PublicDept {
  slug: string
  name: string
}

export default function Login() {
  const theme = useTheme()
  const isDark = theme.palette.mode === 'dark'
  const { mode, toggleColorMode } = useColorMode()
  const [authTab, setAuthTab] = useState(0) // 0 = Sign In, 1 = Register

  // Sign In state
  const [identifier, setIdentifier] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [successMsg, setSuccessMsg] = useState('')
  const [loading, setLoading] = useState(false)

  // Register state
  const [departments, setDepartments] = useState<PublicDept[]>([])
  const [regName, setRegName] = useState('')
  const [regEmail, setRegEmail] = useState('')
  const [regPassword, setRegPassword] = useState('')
  const [regPasswordConfirm, setRegPasswordConfirm] = useState('')
  const [regDeptSlug, setRegDeptSlug] = useState('')
  const [connectMailSync, setConnectMailSync] = useState(false)
  const [imapHost, setImapHost] = useState('imap.gmail.com')
  const [imapPort, setImapPort] = useState(993)
  const [mailAppPassword, setMailAppPassword] = useState('')

  const { login } = useAuth()
  const navigate = useNavigate()

  useEffect(() => {
    axios
      .get<PublicDept[]>('/api/v1/auth/departments-public')
      .then((res) => setDepartments(res.data || []))
      .catch(() => setDepartments([]))
  }, [])

  const handleSignIn = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setSuccessMsg('')
    setLoading(true)

    try {
      await login({ username: identifier.trim(), password })
      navigate('/')
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Login failed. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setSuccessMsg('')

    if (regPassword.length < 8) {
      setError('Password must be at least 8 characters.')
      return
    }
    if (regPassword !== regPasswordConfirm) {
      setError('Passwords do not match.')
      return
    }
    if (connectMailSync && !mailAppPassword.trim()) {
      setError('Enter your email App Password to enable auto-sync, or turn off email sync for now.')
      return
    }

    setLoading(true)
    try {
      const { data } = await axios.post('/api/v1/auth/register', {
        email: regEmail.trim().toLowerCase(),
        full_name: regName.trim(),
        password: regPassword,
        department_slug: regDeptSlug || null,
        connect_email_sync: connectMailSync,
        imap_host: connectMailSync ? imapHost.trim() : null,
        imap_port: imapPort,
        mail_app_password: connectMailSync ? mailAppPassword : null,
      })
      setSuccessMsg(
        data?.message || 'Account created! Once an Administrator approves it, sign in with your email.'
      )
      setIdentifier(regEmail.trim().toLowerCase())
      setPassword('')
      setRegPassword('')
      setRegPasswordConfirm('')
      setMailAppPassword('')
      setAuthTab(0)
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Registration failed. Please check your details.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <Box
      sx={{
        minHeight: '100vh',
        position: 'relative',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        px: 2,
        py: 3,
        backgroundColor: theme.palette.background.default,
        backgroundImage: isDark
          ? `radial-gradient(640px circle at 50% 0%, ${alpha(theme.palette.primary.main, 0.14)}, transparent 65%)`
          : `radial-gradient(680px circle at 50% 0%, ${alpha(theme.palette.primary.main, 0.08)}, transparent 65%)`,
      }}
    >
      {/* Corner Theme Toggle */}
      <Box sx={{ position: 'fixed', top: 18, right: 20 }}>
        <Tooltip title={`Switch to ${mode === 'dark' ? 'Light' : 'Dark'} mode`}>
          <IconButton
            size="small"
            onClick={toggleColorMode}
            sx={{
              width: 34,
              height: 34,
              border: `1px solid ${theme.palette.divider}`,
              backgroundColor: theme.palette.background.paper,
              color: theme.palette.text.secondary,
              '&:hover': { color: theme.palette.text.primary },
            }}
          >
            {mode === 'dark' ? <Sun size={16} strokeWidth={1.75} /> : <Moon size={16} strokeWidth={1.75} />}
          </IconButton>
        </Tooltip>
      </Box>

      <Card
        sx={{
          maxWidth: authTab === 1 ? 460 : 410,
          width: '100%',
          borderRadius: '14px',
          boxShadow: isDark
            ? '0 24px 56px -12px rgba(0, 0, 0, 0.6)'
            : '0 20px 44px -16px rgba(15, 23, 42, 0.1)',
        }}
      >
        <CardContent sx={{ p: { xs: 3, sm: 3.75 } }}>
          {/* Brand Lockup */}
          <Box sx={{ mb: 2 }}>
            <Box sx={{ display: 'flex', alignItems: 'baseline', gap: 0.75, mb: 1.5 }}>
              <Typography
                sx={{
                  fontStyle: 'italic',
                  fontWeight: 900,
                  fontSize: '1.6rem',
                  letterSpacing: '0.02em',
                  color: theme.palette.primary.main,
                  lineHeight: 1,
                }}
              >
                Orbit
              </Typography>
              <Typography
                sx={{
                  fontSize: '0.78rem',
                  fontWeight: 500,
                  letterSpacing: '0.02em',
                  color: theme.palette.text.secondary,
                }}
              >
                by USAV Solutions
              </Typography>
            </Box>

            <Tabs
              value={authTab}
              onChange={(_, v) => {
                setAuthTab(v)
                setError('')
              }}
              variant="fullWidth"
              sx={{ mb: 2, borderBottom: `1px solid ${theme.palette.divider}` }}
            >
              <Tab label="Sign In" />
              <Tab label="Register with Email" />
            </Tabs>

            <Typography variant="body2" color="text.secondary">
              {authTab === 0
                ? 'Sign in with your individual work email (or username).'
                : 'Create your own account to stop sharing the admin login.'}
            </Typography>
          </Box>

          {error && (
            <Alert severity="error" sx={{ mb: 2, borderRadius: '8px' }}>
              {error}
            </Alert>
          )}
          {successMsg && (
            <Alert severity="success" sx={{ mb: 2, borderRadius: '8px' }}>
              {successMsg}
            </Alert>
          )}

          {authTab === 0 ? (
            <>
              <form onSubmit={handleSignIn}>
                <TextField
                  fullWidth
                  size="small"
                  label="Email or Username"
                  placeholder="you@usavsolutions.com"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  margin="normal"
                  required
                  autoFocus
                  autoComplete="username"
                />
                <TextField
                  fullWidth
                  size="small"
                  label="Password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  margin="normal"
                  required
                  autoComplete="current-password"
                />
                <Button
                  type="submit"
                  fullWidth
                  variant="contained"
                  disabled={loading}
                  endIcon={!loading ? <ArrowRight size={15} strokeWidth={2} /> : undefined}
                  sx={{ mt: 2.25, py: 1.05, fontSize: '0.86rem' }}
                >
                  {loading ? <CircularProgress size={20} color="inherit" /> : 'Sign In'}
                </Button>
              </form>

              <Divider sx={{ my: 2.5 }}>
                <Typography variant="caption" color="text.secondary" sx={{ letterSpacing: '0.08em' }}>
                  OR CONTINUE WITH
                </Typography>
              </Divider>

              <SeaTalkLoginButton size="large" theme={mode} align="center" />
            </>
          ) : (
            <form onSubmit={handleRegister}>
              <Stack spacing={1.5}>
                <TextField
                  fullWidth
                  size="small"
                  label="Full Name"
                  value={regName}
                  onChange={(e) => setRegName(e.target.value)}
                  required
                />
                <TextField
                  fullWidth
                  size="small"
                  label="Work Email"
                  type="email"
                  placeholder="you@usavsolutions.com"
                  value={regEmail}
                  onChange={(e) => setRegEmail(e.target.value)}
                  required
                />
                {departments.length > 0 && (
                  <FormControl size="small" fullWidth>
                    <InputLabel>Department</InputLabel>
                    <Select
                      label="Department"
                      value={regDeptSlug}
                      onChange={(e) => setRegDeptSlug(e.target.value)}
                    >
                      <MenuItem value="">Select department (optional)</MenuItem>
                      {departments.map((d) => (
                        <MenuItem key={d.slug} value={d.slug}>
                          {d.name}
                        </MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                )}
                <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.25}>
                  <TextField
                    fullWidth
                    size="small"
                    label="Password (min 8)"
                    type="password"
                    value={regPassword}
                    onChange={(e) => setRegPassword(e.target.value)}
                    required
                  />
                  <TextField
                    fullWidth
                    size="small"
                    label="Confirm Password"
                    type="password"
                    value={regPasswordConfirm}
                    onChange={(e) => setRegPasswordConfirm(e.target.value)}
                    required
                  />
                </Stack>

                <Divider sx={{ my: 0.5 }} />

                <FormControlLabel
                  control={
                    <Switch
                      size="small"
                      checked={connectMailSync}
                      onChange={(_, c) => setConnectMailSync(c)}
                    />
                  }
                  label={
                    <Stack direction="row" spacing={0.75} alignItems="center">
                      <Mail size={14} />
                      <Typography variant="caption" fontWeight={600}>
                        Auto-sync my email inbox after approval
                      </Typography>
                    </Stack>
                  }
                />

                {connectMailSync && (
                  <Stack spacing={1.25} sx={{ p: 1.5, borderRadius: '8px', border: `1px solid ${theme.palette.divider}` }}>
                    <Stack direction="row" spacing={0.75}>
                      <Button size="small" variant="outlined" onClick={() => { setImapHost('imap.gmail.com'); setImapPort(993) }}>
                        Gmail
                      </Button>
                      <Button size="small" variant="outlined" onClick={() => { setImapHost('imap.zoho.com'); setImapPort(993) }}>
                        Zoho
                      </Button>
                      <Button size="small" variant="outlined" onClick={() => { setImapHost('outlook.office365.com'); setImapPort(993) }}>
                        Outlook
                      </Button>
                    </Stack>
                    <Stack direction="row" spacing={1}>
                      <TextField
                        size="small"
                        label="IMAP Host"
                        value={imapHost}
                        onChange={(e) => setImapHost(e.target.value)}
                        fullWidth
                      />
                      <TextField
                        size="small"
                        label="Port"
                        type="number"
                        value={imapPort}
                        onChange={(e) => setImapPort(Number(e.target.value))}
                        sx={{ width: 96 }}
                      />
                    </Stack>
                    <TextField
                      size="small"
                      label="Email App Password (encrypted)"
                      type="password"
                      value={mailAppPassword}
                      onChange={(e) => setMailAppPassword(e.target.value)}
                      fullWidth
                    />
                    <Typography variant="caption" color="text.secondary">
                      Or skip this and sign in with Google / Zoho Mail OAuth inside Orbit Mail after approval.
                    </Typography>
                  </Stack>
                )}

                <Button
                  type="submit"
                  fullWidth
                  variant="contained"
                  disabled={loading}
                  startIcon={!loading ? <UserPlus size={15} /> : undefined}
                  sx={{ py: 1.05, fontSize: '0.86rem' }}
                >
                  {loading ? <CircularProgress size={20} color="inherit" /> : 'Request Account'}
                </Button>
              </Stack>
            </form>
          )}
        </CardContent>
      </Card>

      <Typography variant="caption" color="text.secondary" sx={{ mt: 2.5, opacity: 0.75 }}>
        Orbit by USAV Solutions
      </Typography>
    </Box>
  )
}
