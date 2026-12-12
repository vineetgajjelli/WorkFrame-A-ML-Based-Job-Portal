import { Component, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, useLocation } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from './App'
import { Providers } from './context'
import './styles.css'

const client = new QueryClient({ defaultOptions: { queries: { staleTime: 15000, retry: 1 } } })

class ErrorBoundary extends Component {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() {
    return this.state.failed ? <main className="shell page"><h1>Something went wrong</h1><button className="button primary" onClick={() => window.location.reload()}>Reload the page</button></main> : this.props.children
  }
}

function ScrollToPage() {
  const { pathname } = useLocation()
  useEffect(() => { window.scrollTo(0, 0) }, [pathname])
  return null
}

createRoot(document.getElementById('root')).render(<ErrorBoundary><QueryClientProvider client={client}>
  <BrowserRouter><Providers><ScrollToPage/><App/></Providers></BrowserRouter>
</QueryClientProvider></ErrorBoundary>)
