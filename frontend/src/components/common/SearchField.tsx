import { ChangeEvent } from 'react'
import { TextField, InputAdornment, TextFieldProps, useTheme } from '@mui/material'
import { Search } from 'lucide-react'

interface SearchFieldProps {
  value: string
  placeholder?: string
  size?: TextFieldProps['size']
  fullWidth?: boolean
  sx?: TextFieldProps['sx']
  onChange: (value: string) => void
  onFocus?: TextFieldProps['onFocus']
  onBlur?: TextFieldProps['onBlur']
}

export default function SearchField({
  value,
  placeholder,
  size = 'small',
  fullWidth = false,
  sx,
  onChange,
  onFocus,
  onBlur,
}: SearchFieldProps) {
  const theme = useTheme()

  const handleChange = (event: ChangeEvent<HTMLInputElement>) => {
    onChange(event.target.value)
  }

  return (
    <TextField
      value={value}
      onChange={handleChange}
      onFocus={onFocus}
      onBlur={onBlur}
      placeholder={placeholder}
      size={size}
      fullWidth={fullWidth}
      sx={sx}
      InputProps={{
        startAdornment: (
          <InputAdornment position="start">
            <Search size={15} strokeWidth={1.75} style={{ color: theme.palette.text.secondary }} />
          </InputAdornment>
        ),
      }}
    />
  )
}
