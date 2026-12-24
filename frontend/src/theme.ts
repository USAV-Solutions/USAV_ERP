import type { PaletteMode } from '@mui/material'
import { alpha, createTheme } from '@mui/material/styles'

// USAV Solutions Official Brand Palette
// Primary Blue: CMYK 100, 88, 0, 6 -> #1A3E93
export const USAV_COLORS = {
  primary: {
    main: '#1A3E93', // Deep Brand Royal Blue
    light: '#4759A3',
    dark: '#122C6B',
    darkModeMain: '#5B82E6', // Accessible Royal Blue on dark surfaces
    darkModeLight: '#7A9BF0',
    darkModeDark: '#3B63C7',
    tint80: '#3355A5',
    tint60: '#4759A3',
    tint40: '#5B66AB',
    tint20: '#6F75B4',
    surface: '#EEF2FA', // Ultra-soft blue tint for selection/chips (light)
    darkSurface: 'rgba(91, 130, 230, 0.14)', // Translucent blue tint (dark)
    contrastText: '#FFFFFF',
  },
  neutral: {
    k88: '#222325', // K88 Deep Charcoal for headings and high-contrast text
    k66: '#57585B', // K66 Industrial Gray for secondary text & icons
    k40: '#9B9CA0',
    k20: '#D1D3D6',
    border: '#E5E7EB',
    surfaceSubtle: '#F8F9FB',
    canvas: '#F3F4F6',
  },
  dark: {
    frame: '#0C0D10',
    sidebar: '#111216',
    paper: '#16181D',
    surfaceSubtle: '#1C1F26',
    surfaceHover: '#222630',
    border: '#262A34',
    borderStrong: '#343A48',
    textPrimary: '#F2F4F8',
    textSecondary: '#9CA3B2',
    textMuted: '#6B7280',
  },
  semantic: {
    success: '#10B981', // Crisp Emerald (Synced, Shipped, Passed)
    successBg: '#ECFDF5',
    warning: '#F59E0B', // Warm Amber (Pending, Review, Hold)
    warningBg: '#FFFBEB',
    error: '#EF4444', // Coral Red (Error, Discrepancy, Failed)
    errorBg: '#FEF2F2',
    info: '#0284C7', // Logistics Blue
    infoBg: '#F0F9FF',
  },
}

export const MONO_FONT_FAMILY = [
  '"JetBrains Mono"',
  '"SFMono-Regular"',
  'ui-monospace',
  'Menlo',
  'Consolas',
  'monospace',
].join(',')

export function createAppTheme(mode: PaletteMode = 'light') {
  const isDark = mode === 'dark'

  const primaryMain = isDark ? USAV_COLORS.primary.darkModeMain : USAV_COLORS.primary.main
  const primaryLight = isDark ? USAV_COLORS.primary.darkModeLight : USAV_COLORS.primary.light
  const primaryDark = isDark ? USAV_COLORS.primary.darkModeDark : USAV_COLORS.primary.dark
  const primarySurface = isDark ? USAV_COLORS.primary.darkSurface : USAV_COLORS.primary.surface

  const bgDefault = isDark ? USAV_COLORS.dark.frame : USAV_COLORS.neutral.canvas
  const bgPaper = isDark ? USAV_COLORS.dark.paper : '#FFFFFF'
  const bgSubtle = isDark ? USAV_COLORS.dark.surfaceSubtle : USAV_COLORS.neutral.surfaceSubtle
  const bgHover = isDark ? USAV_COLORS.dark.surfaceHover : '#F3F5F9'
  const borderHairline = isDark ? USAV_COLORS.dark.border : USAV_COLORS.neutral.border
  const borderStrong = isDark ? USAV_COLORS.dark.borderStrong : '#D1D5DB'
  const textPrimary = isDark ? USAV_COLORS.dark.textPrimary : USAV_COLORS.neutral.k88
  const textSecondary = isDark ? USAV_COLORS.dark.textSecondary : USAV_COLORS.neutral.k66

  return createTheme({
    palette: {
      mode,
      primary: {
        main: primaryMain,
        light: primaryLight,
        dark: primaryDark,
        contrastText: '#FFFFFF',
      },
      secondary: {
        main: isDark ? '#9CA3B2' : USAV_COLORS.neutral.k66,
        light: isDark ? '#C4CAD6' : USAV_COLORS.neutral.k40,
        dark: isDark ? '#E5E7EB' : USAV_COLORS.neutral.k88,
        contrastText: isDark ? '#0C0D10' : '#FFFFFF',
      },
      success: {
        main: isDark ? '#34D399' : USAV_COLORS.semantic.success,
      },
      warning: {
        main: isDark ? '#FBBF24' : USAV_COLORS.semantic.warning,
      },
      error: {
        main: isDark ? '#F87171' : USAV_COLORS.semantic.error,
      },
      info: {
        main: isDark ? '#38BDF8' : USAV_COLORS.semantic.info,
      },
      text: {
        primary: textPrimary,
        secondary: textSecondary,
      },
      background: {
        default: bgDefault,
        paper: bgPaper,
      },
      divider: borderHairline,
      action: {
        hover: bgHover,
        selected: primarySurface,
      },
    },
    typography: {
      fontFamily: [
        '"Inter"',
        '-apple-system',
        'BlinkMacSystemFont',
        '"SF Pro Text"',
        '"Segoe UI"',
        'sans-serif',
      ].join(','),
      h4: {
        fontWeight: 650,
        color: textPrimary,
        letterSpacing: '-0.025em',
      },
      h5: {
        fontWeight: 650,
        color: textPrimary,
        letterSpacing: '-0.02em',
      },
      h6: {
        fontWeight: 600,
        color: textPrimary,
        letterSpacing: '-0.015em',
      },
      subtitle1: {
        fontWeight: 500,
        color: textSecondary,
      },
      subtitle2: {
        fontWeight: 600,
        color: textPrimary,
        letterSpacing: '-0.01em',
      },
      body2: {
        fontSize: '0.84rem',
      },
      button: {
        fontWeight: 550,
        letterSpacing: '-0.01em',
      },
    },
    shape: {
      borderRadius: 8,
    },
    components: {
      MuiCssBaseline: {
        styleOverrides: {
          ':root': {
            '--usav-frame': bgDefault,
            '--usav-sidebar': isDark ? USAV_COLORS.dark.sidebar : '#F7F8FA',
            '--usav-paper': bgPaper,
            '--usav-subtle': bgSubtle,
            '--usav-border': borderHairline,
            '--usav-accent': primaryMain,
            '--usav-accent-surface': primarySurface,
            '--usav-mono': MONO_FONT_FAMILY,
          },
          body: {
            backgroundColor: bgDefault,
            color: textPrimary,
            fontFeatureSettings: '"cv02", "cv03", "cv04", "cv11"',
            WebkitFontSmoothing: 'antialiased',
            MozOsxFontSmoothing: 'grayscale',
          },
          '*::-webkit-scrollbar': {
            width: 7,
            height: 7,
          },
          '*::-webkit-scrollbar-track': {
            background: 'transparent',
          },
          '*::-webkit-scrollbar-thumb': {
            backgroundColor: isDark ? 'rgba(255,255,255,0.14)' : 'rgba(24,24,27,0.14)',
            borderRadius: 999,
          },
          '*::-webkit-scrollbar-thumb:hover': {
            backgroundColor: isDark ? 'rgba(255,255,255,0.24)' : 'rgba(24,24,27,0.24)',
          },
        },
      },
      MuiButton: {
        defaultProps: {
          disableElevation: true,
        },
        styleOverrides: {
          root: {
            textTransform: 'none',
            borderRadius: 7,
            fontWeight: 550,
            fontSize: '0.825rem',
            boxShadow: 'none',
            transition: 'background-color 0.14s ease, border-color 0.14s ease, color 0.14s ease',
            '&:hover': {
              boxShadow: 'none',
            },
          },
          containedPrimary: {
            backgroundColor: primaryMain,
            color: '#FFFFFF',
            '&:hover': {
              backgroundColor: primaryDark,
            },
          },
          outlined: {
            borderColor: borderHairline,
            '&:hover': {
              borderColor: borderStrong,
              backgroundColor: bgHover,
            },
          },
          outlinedInherit: {
            borderColor: borderHairline,
          },
          sizeSmall: {
            padding: '4px 10px',
            fontSize: '0.79rem',
          },
        },
      },
      MuiIconButton: {
        styleOverrides: {
          root: {
            borderRadius: 7,
            transition: 'background-color 0.14s ease, color 0.14s ease',
          },
        },
      },
      MuiPaper: {
        defaultProps: {
          elevation: 0,
        },
        styleOverrides: {
          root: {
            backgroundImage: 'none',
            backgroundColor: bgPaper,
            border: `1px solid ${borderHairline}`,
            boxShadow: isDark
              ? 'none'
              : '0 1px 2px 0 rgba(16, 24, 40, 0.03)',
          },
          elevation0: {
            boxShadow: 'none',
            border: `1px solid ${borderHairline}`,
          },
        },
      },
      MuiCard: {
        defaultProps: {
          elevation: 0,
        },
        styleOverrides: {
          root: {
            borderRadius: 10,
            border: `1px solid ${borderHairline}`,
            backgroundColor: bgPaper,
          },
        },
      },
      MuiDivider: {
        styleOverrides: {
          root: {
            borderColor: borderHairline,
          },
        },
      },
      MuiOutlinedInput: {
        styleOverrides: {
          root: {
            borderRadius: 7,
            backgroundColor: isDark ? USAV_COLORS.dark.surfaceSubtle : '#FFFFFF',
            fontSize: '0.84rem',
            transition: 'border-color 0.14s ease, box-shadow 0.14s ease',
            '& .MuiOutlinedInput-notchedOutline': {
              borderColor: borderHairline,
            },
            '&:hover .MuiOutlinedInput-notchedOutline': {
              borderColor: borderStrong,
            },
            '&.Mui-focused .MuiOutlinedInput-notchedOutline': {
              borderColor: primaryMain,
              borderWidth: 1.5,
            },
            '&.Mui-focused': {
              boxShadow: `0 0 0 3px ${alpha(primaryMain, isDark ? 0.18 : 0.1)}`,
            },
          },
          inputSizeSmall: {
            paddingTop: 7,
            paddingBottom: 7,
          },
        },
      },
      MuiTableHead: {
        styleOverrides: {
          root: {
            backgroundColor: bgSubtle,
            '& .MuiTableCell-head': {
              backgroundColor: bgSubtle,
              color: textSecondary,
              fontWeight: 600,
              fontSize: '0.72rem',
              textTransform: 'uppercase',
              letterSpacing: '0.045em',
              borderBottom: `1px solid ${borderHairline}`,
              padding: '9px 12px',
              whiteSpace: 'nowrap',
            },
          },
        },
      },
      MuiTableCell: {
        styleOverrides: {
          root: {
            borderBottom: `1px solid ${isDark ? 'rgba(255,255,255,0.055)' : '#EEF0F4'}`,
            padding: '9px 12px',
            fontSize: '0.83rem',
            color: textPrimary,
            fontVariantNumeric: 'tabular-nums',
          },
        },
      },
      MuiTableRow: {
        styleOverrides: {
          root: {
            transition: 'background-color 0.1s ease',
            '&:hover': {
              backgroundColor: `${bgHover} !important`,
            },
            '&.Mui-selected, &.Mui-selected:hover': {
              backgroundColor: `${primarySurface} !important`,
            },
          },
        },
      },
      MuiChip: {
        styleOverrides: {
          root: {
            fontWeight: 550,
            borderRadius: 6,
            height: 23,
            fontSize: '0.74rem',
            letterSpacing: '-0.005em',
          },
          colorPrimary: {
            backgroundColor: alpha(primaryMain, isDark ? 0.18 : 0.1),
            color: isDark ? USAV_COLORS.primary.darkModeLight : USAV_COLORS.primary.main,
          },
          colorSuccess: {
            backgroundColor: alpha(USAV_COLORS.semantic.success, isDark ? 0.18 : 0.12),
            color: isDark ? '#34D399' : '#047857',
          },
          colorWarning: {
            backgroundColor: alpha(USAV_COLORS.semantic.warning, isDark ? 0.2 : 0.14),
            color: isDark ? '#FBBF24' : '#B45309',
          },
          colorError: {
            backgroundColor: alpha(USAV_COLORS.semantic.error, isDark ? 0.18 : 0.12),
            color: isDark ? '#F87171' : '#B91C1C',
          },
          colorInfo: {
            backgroundColor: alpha(USAV_COLORS.semantic.info, isDark ? 0.18 : 0.12),
            color: isDark ? '#38BDF8' : '#0369A1',
          },
        },
      },
      MuiTabs: {
        styleOverrides: {
          root: {
            minHeight: 38,
          },
          indicator: {
            height: 2,
            borderRadius: 2,
          },
        },
      },
      MuiTab: {
        styleOverrides: {
          root: {
            textTransform: 'none',
            minHeight: 38,
            fontWeight: 550,
            fontSize: '0.83rem',
          },
        },
      },
      MuiDialog: {
        styleOverrides: {
          paper: {
            borderRadius: 12,
            border: `1px solid ${borderHairline}`,
            boxShadow: isDark
              ? '0 24px 48px -12px rgba(0, 0, 0, 0.7)'
              : '0 20px 40px -12px rgba(15, 23, 42, 0.16)',
          },
        },
      },
      MuiMenu: {
        styleOverrides: {
          paper: {
            borderRadius: 9,
            border: `1px solid ${borderHairline}`,
            boxShadow: isDark
              ? '0 14px 32px rgba(0, 0, 0, 0.55)'
              : '0 10px 28px rgba(15, 23, 42, 0.1)',
          },
        },
      },
      MuiMenuItem: {
        styleOverrides: {
          root: {
            fontSize: '0.83rem',
            borderRadius: 6,
            margin: '2px 5px',
            paddingTop: 6,
            paddingBottom: 6,
          },
        },
      },
      MuiTooltip: {
        styleOverrides: {
          tooltip: {
            backgroundColor: isDark ? '#262A34' : '#18181B',
            color: '#F4F4F5',
            fontSize: '0.73rem',
            fontWeight: 500,
            borderRadius: 6,
            padding: '5px 9px',
            border: isDark ? `1px solid ${borderStrong}` : 'none',
          },
        },
      },
      MuiAppBar: {
        styleOverrides: {
          root: {
            backgroundColor: bgPaper,
            color: textPrimary,
            boxShadow: 'none',
            borderBottom: `1px solid ${borderHairline}`,
          },
        },
      },
      MuiDrawer: {
        styleOverrides: {
          paper: {
            backgroundColor: isDark ? USAV_COLORS.dark.sidebar : '#F7F8FA',
            borderRight: `1px solid ${borderHairline}`,
            borderTop: 'none',
            borderBottom: 'none',
            borderLeft: 'none',
          },
        },
      },
      // @ts-expect-error MuiDataGrid augmentation is provided by @mui/x-data-grid
      MuiDataGrid: {
        styleOverrides: {
          root: {
            border: `1px solid ${borderHairline}`,
            borderRadius: 10,
            backgroundColor: bgPaper,
            fontSize: '0.83rem',
            fontVariantNumeric: 'tabular-nums',
            '& .MuiDataGrid-columnHeaders': {
              backgroundColor: bgSubtle,
              borderBottom: `1px solid ${borderHairline}`,
              color: textSecondary,
              fontSize: '0.72rem',
              fontWeight: 600,
              textTransform: 'uppercase',
              letterSpacing: '0.045em',
            },
            '& .MuiDataGrid-cell': {
              borderBottom: `1px solid ${isDark ? 'rgba(255,255,255,0.055)' : '#EEF0F4'}`,
            },
            '& .MuiDataGrid-row:hover': {
              backgroundColor: bgHover,
            },
            '& .MuiDataGrid-row.Mui-selected': {
              backgroundColor: primarySurface,
              '&:hover': {
                backgroundColor: primarySurface,
              },
            },
            '& .MuiDataGrid-footerContainer': {
              borderTop: `1px solid ${borderHairline}`,
            },
          },
        },
      },
    },
  })
}

// Backwards-compatible default export for any static consumer
export const theme = createAppTheme('light')
