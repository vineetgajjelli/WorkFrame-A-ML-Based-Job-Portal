import { createContext, useContext, useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { authPost, restoreSession, setToken } from './api'

const Session = createContext(null)
const Feedback = createContext(null)

export function Providers({ children }) {
  const queryClient = useQueryClient()
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const [toast, show] = useState('')
  const [theme, setTheme] = useState(() => localStorage.getItem('workframe-theme') || 'light')

  useEffect(() => {
    let mounted = true
    const expire = () => { setUser(null); queryClient.clear() }
    window.addEventListener('session-expired', expire)
    if (sessionStorage.getItem('workframe-session')) {
      restoreSession().then(value => { if (mounted) setUser(value) }).catch(() => {}).finally(() => {
        if (mounted) setLoading(false)
      })
    } else setLoading(false)
    return () => { mounted = false; window.removeEventListener('session-expired', expire) }
  }, [queryClient])

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('workframe-theme', theme)
  }, [theme])

  useEffect(() => {
    if (toast) {
      const timer = setTimeout(() => show(''), 4500)
      return () => clearTimeout(timer)
    }
  }, [toast])

  async function login(data) {
    const session = await authPost('login', data)
    setToken(session.access)
    setUser(session.user)
    sessionStorage.setItem('workframe-session', '1')
    queryClient.clear()
  }

  async function logout() {
    await authPost('logout')
    setToken(null)
    setUser(null)
    sessionStorage.removeItem('workframe-session')
    queryClient.clear()
  }

  return <Session.Provider value={{ user, loading, login, logout, setUser }}>
    <Feedback.Provider value={{ show, theme, setTheme }}>
      {children}{toast && <div className="toast" role="status">{toast}</div>}
    </Feedback.Provider>
  </Session.Provider>
}

export const useSession = () => useContext(Session)
export const useFeedback = () => useContext(Feedback)
