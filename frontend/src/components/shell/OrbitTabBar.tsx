import { Box, IconButton, Tooltip, Typography, alpha, useTheme } from '@mui/material'
import { Plus, Pin, X } from 'lucide-react'
import { useOrbitTabs } from '../../context/OrbitTabsContext'

interface OrbitTabBarProps {
  onNewTabClick: () => void
}

export default function OrbitTabBar({ onNewTabClick }: OrbitTabBarProps) {
  const theme = useTheme()
  const isDark = theme.palette.mode === 'dark'
  const { tabs, activeTabId, switchTab, closeTab } = useOrbitTabs()

  return (
    <Box
      sx={{
        display: { xs: 'none', sm: 'flex' },
        alignItems: 'center',
        gap: 0.5,
        px: 1.5,
        height: 36,
        flexShrink: 0,
        overflowX: 'auto',
        overflowY: 'hidden',
        borderBottom: `1px solid ${theme.palette.divider}`,
        backgroundColor: isDark ? alpha('#FFFFFF', 0.02) : alpha('#0F172A', 0.02),
        '&::-webkit-scrollbar': { height: 0 },
      }}
    >
      {tabs.map((tab) => {
        const isActive = tab.id === activeTabId
        return (
          <Box
            key={tab.id}
            onClick={() => switchTab(tab.id)}
            sx={{
              display: 'flex',
              alignItems: 'center',
              gap: 0.75,
              px: 1.15,
              height: 27,
              maxWidth: 190,
              flexShrink: 0,
              borderRadius: '7px',
              cursor: 'pointer',
              border: `1px solid ${isActive ? alpha(theme.palette.primary.main, 0.35) : 'transparent'}`,
              backgroundColor: isActive
                ? theme.palette.background.paper
                : 'transparent',
              color: isActive ? theme.palette.text.primary : theme.palette.text.secondary,
              boxShadow: isActive && !isDark ? '0 1px 2px rgba(15, 23, 42, 0.06)' : 'none',
              transition: 'all 0.12s ease',
              '&:hover': {
                backgroundColor: isActive
                  ? theme.palette.background.paper
                  : theme.palette.action.hover,
                color: theme.palette.text.primary,
              },
            }}
          >
            {tab.pinned && (
              <Pin
                size={11}
                strokeWidth={2}
                style={{ color: isActive ? theme.palette.primary.main : theme.palette.text.secondary, flexShrink: 0 }}
              />
            )}
            <Typography
              noWrap
              sx={{
                fontSize: '0.76rem',
                fontWeight: isActive ? 600 : 500,
                lineHeight: 1,
              }}
            >
              {tab.title}
            </Typography>
            {!tab.pinned && (
              <IconButton
                size="small"
                onClick={(e) => {
                  e.stopPropagation()
                  closeTab(tab.id)
                }}
                sx={{
                  p: 0.25,
                  ml: 0.15,
                  color: 'inherit',
                  opacity: isActive ? 0.8 : 0.45,
                  '&:hover': { opacity: 1, backgroundColor: alpha(theme.palette.text.primary, 0.08) },
                }}
              >
                <X size={12} strokeWidth={2} />
              </IconButton>
            )}
          </Box>
        )
      })}

      <Tooltip title="Open module tab (Ctrl+K)">
        <IconButton
          size="small"
          onClick={onNewTabClick}
          sx={{
            width: 24,
            height: 24,
            ml: 0.25,
            flexShrink: 0,
            color: theme.palette.text.secondary,
            borderRadius: '6px',
            '&:hover': {
              color: theme.palette.text.primary,
              backgroundColor: theme.palette.action.hover,
            },
          }}
        >
          <Plus size={14} strokeWidth={2} />
        </IconButton>
      </Tooltip>
    </Box>
  )
}
