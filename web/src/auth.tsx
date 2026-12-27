import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'

import { api, setCsrfToken, unwrap, type Me } from './api/client'
import { setOwnerName } from './map/relationships'
import { inApp, platform } from './native/app'
import { keep } from './native/keep'

interface AuthState {
  me: Me | null
  loading: boolean
  /** The atlas did not answer at all, as when the computer it lives on is off. */
  unreachable: boolean
  /** Asks again whether it is there. */
  retry: () => void
  signIn: (email: string, password: string) => Promise<void>
  signOut: () => Promise<void>
  /** Asks again who is signed in, after they changed what they are called. */
  refresh: () => Promise<void>
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null)
  const [loading, setLoading] = useState(true)
  const [unreachable, setUnreachable] = useState(false)
  const [tries, setTries] = useState(0)

  useEffect(() => {
    let cancelled = false
    api
      .GET('/api/v1/auth/me')
      .then((result) => {
        if (cancelled) return
        if (result.response.ok && result.data) {
          setCsrfToken(result.data.csrf_token)
          setMe(result.data)
        }
        // Anything the API says of itself is an answer. What stands before it, when the API
        // is not running, says a server error.
        setUnreachable(result.response.status >= 500)
      })
      .catch(() => !cancelled && setUnreachable(true))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [tries])
  const retry = useCallback(() => {
    setLoading(true)
    setTries((n) => n + 1)
  }, [])

  const signIn = useCallback(async (email: string, password: string) => {
    let user: Me
    if (inApp) {
      const device = platform === 'ios' ? 'iPhone' : 'Android phone'
      const signed = unwrap(await api.POST('/api/v1/auth/app/login', { body: { email, password, device } }))
      await keep({ token: signed.token })
      user = signed.me
    } else user = unwrap(await api.POST('/api/v1/auth/login', { body: { email, password } }))
    setCsrfToken(user.csrf_token)
    setMe(user)
  }, [])

  const signOut = useCallback(async () => {
    // On a phone the sign-in is forgotten here whether or not the atlas can be told.
    try {
      await api.POST('/api/v1/auth/logout')
    } finally {
      if (inApp) await keep({ token: null })
    }
    setCsrfToken(null)
    setMe(null)
  }, [])

  const refresh = useCallback(async () => {
    const user = unwrap(await api.GET('/api/v1/auth/me'))
    setCsrfToken(user.csrf_token)
    setMe(user)
  }, [])

  // What the owner is called is how a sentence about them is told from one about anybody else.
  const name = me?.name ?? null
  useEffect(() => setOwnerName(name), [name])

  const value = useMemo(
    () => ({ me, loading, unreachable, retry, signIn, signOut, refresh }),
    [me, loading, unreachable, retry, signIn, signOut, refresh],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthState {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth must be used inside AuthProvider')
  return value
}
