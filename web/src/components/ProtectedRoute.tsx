import { Navigate } from 'react-router-dom'
import { useAuth } from '../stores/auth'

export function ProtectedRoute({ children, adminOnly = false }: {
  children: React.ReactNode
  adminOnly?: boolean
}) {
  const { token, isAdmin } = useAuth()
  if (!token) return <Navigate to="/login" />
  if (adminOnly && !isAdmin) return <Navigate to="/dashboard" />
  return <>{children}</>
}
