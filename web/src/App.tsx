import { Routes, Route, Navigate } from 'react-router-dom'
import { AuthContext, useAuthProvider } from './stores/auth'
import { ProtectedRoute } from './components/ProtectedRoute'
import LoginPage from './pages/LoginPage'
import DashboardPage from './pages/DashboardPage'
import AppLayout from './components/AppLayout'
import TenantsPage from './pages/admin/TenantsPage'
import MonitorPage from './pages/admin/MonitorPage'

export default function App() {
  const auth = useAuthProvider()

  return (
    <AuthContext.Provider value={auth}>
      <Routes>
        <Route path="/login" element={
          auth.token ? <Navigate to="/dashboard" /> : <LoginPage />
        } />
        <Route element={<ProtectedRoute><AppLayout /></ProtectedRoute>}>
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/admin/tenants" element={
            <ProtectedRoute adminOnly><TenantsPage /></ProtectedRoute>
          } />
          <Route path="/admin/monitor" element={
            <ProtectedRoute adminOnly><MonitorPage /></ProtectedRoute>
          } />
        </Route>
        <Route path="*" element={<Navigate to={auth.token ? '/dashboard' : '/login'} />} />
      </Routes>
    </AuthContext.Provider>
  )
}
