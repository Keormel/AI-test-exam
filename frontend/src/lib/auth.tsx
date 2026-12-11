import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { get, getToken, post, setToken, getDemoToken, setDemoToken } from './api'
import type { Meta, Role, SessionUser } from './types'

interface AuthState {
  user: SessionUser | null
  meta: Meta | null
  ready: boolean
  login: (email: string, password: string) => Promise<SessionUser>
  demoLogin: (role: Role) => Promise<SessionUser>
  startDemo: () => Promise<void>
  logout: () => void
  refreshMeta: () => Promise<void>
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<SessionUser | null>(null)
  const [meta, setMeta] = useState<Meta | null>(null)
  const [ready, setReady] = useState(false)

  const refreshMeta = useCallback(async () => {
    setMeta(await get<Meta>('/meta'))
  }, [])

  const logout = useCallback(() => {
    setToken(null)
    setDemoToken(null)
    setUser(null)
    setMeta(null)
  }, [])

  useEffect(() => {
    const onLogout = () => {
      setUser(null)
      setMeta(null)
    }
    window.addEventListener('relevo:logout', onLogout)
    return () => window.removeEventListener('relevo:logout', onLogout)
  }, [])

  useEffect(() => {
    if (!getToken()) {
      setReady(true)
      return
    }
    Promise.all([get<SessionUser>('/auth/me'), get<Meta>('/meta')])
      .then(([u, m]) => {
        setUser(u)
        setMeta(m)
      })
      .catch(() => { setToken(null); setDemoToken(null) })
      .finally(() => setReady(true))
  }, [])

  const accept = useCallback(async (res: { token: string; user: SessionUser }) => {
    setToken(res.token)
    setUser(res.user)
    setMeta(await get<Meta>('/meta'))
    return res.user
  }, [])

  const login = useCallback(
    async (email: string, password: string) => accept(await post<{ token: string; user: SessionUser }>('/auth/login', { email, password })),
    [accept],
  )
  const demoLogin = useCallback(
    async (role: Role) => {
      if (!getDemoToken()) {
        setToken(null)
        const demo = await post<{ demo_token: string }>('/demo/sessions')
        setDemoToken(demo.demo_token)
      }
      return accept(await post<{ token: string; user: SessionUser }>('/auth/demo-login', { role }))
    },
    [accept],
  )

  const startDemo = useCallback(async () => {
    setToken(null)
    setDemoToken(null)
    const demo = await post<{ demo_token: string }>('/demo/sessions')
    setDemoToken(demo.demo_token)
    await accept(await post<{ token: string; user: SessionUser }>('/auth/demo-login', { role: 'manager' }))
  }, [accept])

  const value = useMemo(() => ({ user, meta, ready, login, demoLogin, startDemo, logout, refreshMeta }), [user, meta, ready, login, demoLogin, startDemo, logout, refreshMeta])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth outside provider')
  return ctx
}
