import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, RouterProvider } from 'react-router'
import './index.css'
import { ApiError } from './lib/api'
import { LanguageProvider } from './lib/language'
import { routes } from './routes'

const client = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      // Being signed out or not allowed will not change by asking again. A dropped connection might.
      retry: (failures, error) => failures < 2 && (!(error instanceof ApiError) || error.status === 0 || error.status >= 500),
    },
  },
})

const root = document.getElementById('root')
if (!root) throw new Error('missing #root')

createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <LanguageProvider>
        <RouterProvider router={createBrowserRouter(routes)} />
      </LanguageProvider>
    </QueryClientProvider>
  </StrictMode>,
)
