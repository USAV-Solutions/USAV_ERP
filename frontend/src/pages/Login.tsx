import { useState } from 'react'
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
  IconButton,
  Tooltip,
  alpha,
  useTheme,
} from '@mui/material'
import { Sun, Moon, ArrowRight } from 'lucide-react'
import { useAuth } from '../hooks/useAuth'
import { useNavigate } from 'react-router-dom'
import { useColorMode } from '../context/ColorModeContext'
import SeaTalkLoginButton from '../components/common/SeaTalkLoginButton'

export default function Login() {
  const theme = useTheme()
  const isDark = theme.palette.mode === 'dark'
  const { mode, toggleColorMode } = useColorMode()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const { login } = useAuth()
  const navigate = useNavigate()

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)

    try {
      await login({ username, password })
      navigate('/')
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Login failed. Please try again.')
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
              '&:hover': {
                color: theme.palette.text.primary,
              },
            }}
          >
            {mode === 'dark' ? <Sun size={16} strokeWidth={1.75} /> : <Moon size={16} strokeWidth={1.75} />}
          </IconButton>
        </Tooltip>
      </Box>

      <Card
        sx={{
          maxWidth: 400,
          width: '100%',
          borderRadius: '14px',
          boxShadow: isDark
            ? '0 24px 56px -12px rgba(0, 0, 0, 0.6)'
            : '0 20px 44px -16px rgba(15, 23, 42, 0.1)',
        }}
      >
        <CardContent sx={{ p: { xs: 3, sm: 4 } }}>
          {/* Brand Lockup */}
          <Box sx={{ mb: 3.25 }}>
            <Box sx={{ display: 'flex', alignItems: 'baseline', gap: 0.75, mb: 1.75 }}>
              <Typography
                sx={{
                  fontStyle: 'italic',
                  fontWeight: 900,
                  fontSize: '1.55rem',
                  letterSpacing: '0.03em',
                  color: theme.palette.primary.main,
                  lineHeight: 1,
                }}
              >
                USAV
              </Typography>
              <Typography
                sx={{
                  fontSize: '0.66rem',
                  fontWeight: 700,
                  letterSpacing: '0.22em',
                  textTransform: 'uppercase',
                  color: theme.palette.text.secondary,
                }}
              >
                solutions
              </Typography>
            </Box>

            <Typography variant="h6" component="h1" sx={{ fontSize: '1.15rem', fontWeight: 650 }}>
              Sign in to workspace
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mt: 0.35 }}>
              Enter your USAV ERP credentials to continue.
            </Typography>
          </Box>

          {error && (
            <Alert severity="error" sx={{ mb: 2, borderRadius: '8px' }}>
              {error}
            </Alert>
          )}

          <form onSubmit={handleSubmit}>
            <TextField
              fullWidth
              size="small"
              label="Username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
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
              sx={{ mt: 2.5, py: 1.05, fontSize: '0.86rem' }}
            >
              {loading ? <CircularProgress size={20} color="inherit" /> : 'Sign In'}
            </Button>
          </form>

          <Divider sx={{ my: 2.75 }}>
            <Typography variant="caption" color="text.secondary" sx={{ letterSpacing: '0.08em' }}>
              OR CONTINUE WITH
            </Typography>
          </Divider>

          <SeaTalkLoginButton size="large" theme={mode} align="center" />
        </CardContent>
      </Card>

      <Typography variant="caption" color="text.secondary" sx={{ mt: 3, opacity: 0.75 }}>
        USAV Solutions · Enterprise Resource Planning
      </Typography>
    </Box>
  )
}
