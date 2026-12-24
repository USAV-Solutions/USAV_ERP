import React from 'react'
import {
  Drawer,
  Box,
  Typography,
  IconButton,
  Divider,
  Stack,
  Tooltip,
  useTheme,
} from '@mui/material'
import { X, ChevronUp, ChevronDown } from 'lucide-react'
import { USAV_COLORS } from '../../theme'

export interface InspectorDrawerProps {
  open: boolean
  onClose: () => void
  title: string
  subtitle?: string
  statusBadge?: React.ReactNode
  width?: number | string
  onPrev?: () => void
  onNext?: () => void
  hasPrev?: boolean
  hasNext?: boolean
  children: React.ReactNode
  footerActions?: React.ReactNode
}

export default function InspectorDrawer({
  open,
  onClose,
  title,
  subtitle,
  statusBadge,
  width = 480,
  onPrev,
  onNext,
  hasPrev = false,
  hasNext = false,
  children,
  footerActions,
}: InspectorDrawerProps) {
  const theme = useTheme()
  const isDark = theme.palette.mode === 'dark'
  const headerBg = isDark ? USAV_COLORS.dark.surfaceSubtle : USAV_COLORS.neutral.surfaceSubtle

  return (
    <Drawer
      anchor="right"
      open={open}
      onClose={onClose}
      variant="temporary"
      elevation={0}
      slotProps={{
        backdrop: {
          sx: {
            backgroundColor: isDark ? 'rgba(6, 7, 10, 0.55)' : 'rgba(15, 23, 42, 0.16)',
            backdropFilter: 'blur(2px)',
          },
        },
      }}
      PaperProps={{
        sx: {
          width: { xs: '100%', sm: width },
          height: { xs: '100%', sm: 'calc(100% - 16px)' },
          m: { xs: 0, sm: '8px' },
          borderRadius: { xs: 0, sm: '12px' },
          boxShadow: isDark
            ? '-12px 0 36px rgba(0, 0, 0, 0.65)'
            : '-12px 0 32px rgba(15, 23, 42, 0.1)',
          border: `1px solid ${theme.palette.divider}`,
          backgroundColor: theme.palette.background.paper,
          display: 'flex',
          flexDirection: 'column',
          overflow: 'hidden',
        },
      }}
    >
      {/* ── HEADER ── */}
      <Box
        sx={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          px: 2.25,
          py: 1.75,
          borderBottom: `1px solid ${theme.palette.divider}`,
          backgroundColor: headerBg,
        }}
      >
        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.4, flex: 1, minWidth: 0, pr: 1 }}>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.25, flexWrap: 'wrap' }}>
            <Typography
              variant="h6"
              noWrap
              sx={{
                fontSize: '0.98rem',
                fontWeight: 650,
                letterSpacing: '-0.015em',
                color: theme.palette.text.primary,
              }}
            >
              {title}
            </Typography>
            {statusBadge}
          </Box>
          {subtitle && (
            <Typography
              variant="body2"
              sx={{ color: theme.palette.text.secondary, fontSize: '0.78rem' }}
              noWrap
            >
              {subtitle}
            </Typography>
          )}
        </Box>

        <Stack direction="row" spacing={0.75} alignItems="center">
          {(onPrev || onNext) && (
            <Box
              sx={{
                display: 'flex',
                alignItems: 'center',
                border: `1px solid ${theme.palette.divider}`,
                borderRadius: '7px',
                backgroundColor: theme.palette.background.paper,
              }}
            >
              <Tooltip title="Previous record (↑)">
                <span>
                  <IconButton size="small" onClick={onPrev} disabled={!hasPrev} sx={{ p: 0.55 }}>
                    <ChevronUp size={15} strokeWidth={1.75} />
                  </IconButton>
                </span>
              </Tooltip>
              <Divider orientation="vertical" flexItem />
              <Tooltip title="Next record (↓)">
                <span>
                  <IconButton size="small" onClick={onNext} disabled={!hasNext} sx={{ p: 0.55 }}>
                    <ChevronDown size={15} strokeWidth={1.75} />
                  </IconButton>
                </span>
              </Tooltip>
            </Box>
          )}

          <Tooltip title="Close (Esc)">
            <IconButton
              size="small"
              onClick={onClose}
              sx={{
                width: 30,
                height: 30,
                border: `1px solid ${theme.palette.divider}`,
                borderRadius: '7px',
                backgroundColor: theme.palette.background.paper,
                color: theme.palette.text.secondary,
                '&:hover': {
                  backgroundColor: theme.palette.action.hover,
                  color: theme.palette.text.primary,
                },
              }}
            >
              <X size={15} strokeWidth={1.75} />
            </IconButton>
          </Tooltip>
        </Stack>
      </Box>

      {/* ── SCROLLABLE BODY ── */}
      <Box
        sx={{
          flex: 1,
          overflowY: 'auto',
          p: 2.25,
          display: 'flex',
          flexDirection: 'column',
          gap: 2.25,
        }}
      >
        {children}
      </Box>

      {/* ── FOOTER ACTIONS ── */}
      {footerActions && (
        <Box
          sx={{
            px: 2.25,
            py: 1.5,
            borderTop: `1px solid ${theme.palette.divider}`,
            backgroundColor: headerBg,
            display: 'flex',
            justifyContent: 'flex-end',
            alignItems: 'center',
            gap: 1.25,
          }}
        >
          {footerActions}
        </Box>
      )}
    </Drawer>
  )
}
