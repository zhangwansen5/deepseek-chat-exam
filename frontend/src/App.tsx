import { useCallback, useEffect, useState } from 'react'
import { fetchMe } from './api/auth'
import { UNAUTHORIZED_EVENT } from './api/http'
import AuthPage from './components/AuthPage'
import ChatApp from './ChatApp'
import { clearSession, getStoredUser, getToken, saveSession } from './lib/storage'
import type { User } from './types'

export default function App() {
  const [user, setUser] = useState<User | null>(() => (getToken() ? getStoredUser() : null))

  const handleLogout = useCallback(() => {
    clearSession()
    setUser(null)
  }, [])

  const handleAuthenticated = useCallback((token: string, nextUser: User) => {
    saveSession(token, nextUser)
    setUser(nextUser)
  }, [])

  useEffect(() => {
    const onUnauthorized = () => setUser(null)
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
  }, [])

  // Refresh the cached profile on load; an expired token triggers UNAUTHORIZED_EVENT.
  useEffect(() => {
    if (!getToken()) return
    let cancelled = false
    fetchMe()
      .then((fresh) => {
        if (cancelled) return
        const token = getToken()
        if (token) saveSession(token, fresh)
        setUser(fresh)
      })
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [])

  if (!user) return <AuthPage onAuthenticated={handleAuthenticated} />
  return <ChatApp user={user} onLogout={handleLogout} />
}
