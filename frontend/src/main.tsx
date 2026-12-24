import React from 'react'
import ReactDOM from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter } from 'react-router-dom'
import App from './App'
import { ColorModeProvider } from './context/ColorModeContext'
import { AuthProvider } from './hooks/useAuth'
import { TrackingSyncProvider } from './context/TrackingSyncContext'
import TrackingSyncPanel from './components/tracking/TrackingSyncPanel'
import { FbaImportProvider } from './context/FbaImportContext'
import FbaImportPanel from './components/fba/FbaImportPanel'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 5 * 60 * 1000,
      retry: 1,
    },
  },
})

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <ColorModeProvider>
          <AuthProvider>
            <TrackingSyncProvider>
              <FbaImportProvider>
                <App />
                <TrackingSyncPanel />
                <FbaImportPanel />
              </FbaImportProvider>
            </TrackingSyncProvider>
          </AuthProvider>
        </ColorModeProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>
)
