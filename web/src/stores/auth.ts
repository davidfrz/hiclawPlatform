import { useState, createContext, useContext } from 'react'

interface AuthState {
  token: string | null
  username: string | null
  isAdmin: boolean
  login: (token: string, username: string, isAdmin: boolean) => void
  logout: () => void
}

export const AuthContext = createContext<AuthState>(null!)

export function useAuth() {
  return useContext(AuthContext)
}

export function useAuthProvider(): AuthState {
  const [token, setToken] = useState<string | null>(
    () => localStorage.getItem('hiclaw_token')
  )
  const [username, setUsername] = useState<string | null>(
    () => localStorage.getItem('hiclaw_username')
  )
  const [isAdmin, setIsAdmin] = useState<boolean>(
    () => localStorage.getItem('hiclaw_is_admin') === 'true'
  )

  const login = (t: string, u: string, admin: boolean) => {
    localStorage.setItem('hiclaw_token', t)
    localStorage.setItem('hiclaw_username', u)
    localStorage.setItem('hiclaw_is_admin', String(admin))
    setToken(t)
    setUsername(u)
    setIsAdmin(admin)
  }

  const logout = () => {
    localStorage.removeItem('hiclaw_token')
    localStorage.removeItem('hiclaw_username')
    localStorage.removeItem('hiclaw_is_admin')
    setToken(null)
    setUsername(null)
    setIsAdmin(false)
  }

  return { token, username, isAdmin, login, logout }
}
