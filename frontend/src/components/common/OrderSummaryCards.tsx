import { Box, Card, CardContent, Grid, Typography, alpha, useTheme } from '@mui/material'
import { ShoppingBag, AlertTriangle, PackageX } from 'lucide-react'

interface OrderSummaryCardsProps {
  totalOrders: number
  unmatchedOrders: number
  unmatchedItems: number
}

export default function OrderSummaryCards({
  totalOrders,
  unmatchedOrders,
  unmatchedItems,
}: OrderSummaryCardsProps) {
  const theme = useTheme()
  const isDark = theme.palette.mode === 'dark'

  const items = [
    {
      label: 'Total Orders',
      value: totalOrders,
      tone: 'primary' as const,
      icon: <ShoppingBag size={15} strokeWidth={1.85} />,
    },
    {
      label: 'Unmatched Orders',
      value: unmatchedOrders,
      tone: 'warning' as const,
      icon: <AlertTriangle size={15} strokeWidth={1.85} />,
    },
    {
      label: 'Unmatched Items',
      value: unmatchedItems,
      tone: 'error' as const,
      icon: <PackageX size={15} strokeWidth={1.85} />,
    },
  ]

  return (
    <Grid container spacing={1.75} sx={{ mb: 2.5 }}>
      {items.map((item) => {
        const accent = theme.palette[item.tone].main
        return (
          <Grid item xs={12} sm={4} key={item.label}>
            <Card>
              <CardContent sx={{ p: 2, '&:last-child': { pb: 2 } }}>
                <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', mb: 1 }}>
                  <Typography color="text.secondary" variant="caption" sx={{ fontWeight: 550, fontSize: '0.76rem' }}>
                    {item.label}
                  </Typography>
                  <Box
                    sx={{
                      width: 28,
                      height: 28,
                      borderRadius: '7px',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      backgroundColor: alpha(accent, isDark ? 0.16 : 0.1),
                      color: accent,
                    }}
                  >
                    {item.icon}
                  </Box>
                </Box>
                <Typography
                  variant="h5"
                  sx={{
                    fontWeight: 700,
                    fontSize: '1.35rem',
                    fontVariantNumeric: 'tabular-nums',
                    color: item.tone === 'primary' ? 'text.primary' : `${item.tone}.main`,
                  }}
                >
                  {item.value}
                </Typography>
              </CardContent>
            </Card>
          </Grid>
        )
      })}
    </Grid>
  )
}
