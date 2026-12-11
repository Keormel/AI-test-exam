import type { ReactNode } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { AuthProvider, useAuth } from './lib/auth'
import { I18nProvider, useI18n } from './lib/i18n'
import { UiProvider } from './lib/ui-state'
import type { Role } from './lib/types'
import { Layout } from './components/Layout'
import { EmptyState, Spinner } from './components/ui'
import Assistant from './pages/Assistant'
import Audit from './pages/Audit'
import Dashboard from './pages/Dashboard'
import EmployeeDetail from './pages/EmployeeDetail'
import Employees from './pages/Employees'
import Leave from './pages/Leave'
import Login from './pages/Login'
import OffboardingNew from './pages/OffboardingNew'
import OnboardingNew from './pages/OnboardingNew'
import ProcessDetail from './pages/ProcessDetail'
import ProcessList from './pages/ProcessList'
import Settings from './pages/Settings'
import Inbox from './pages/Inbox'
import Knowledge from './pages/Knowledge'
import Demo from './pages/Demo'

function Protected({ children, roles }: { children: ReactNode; roles?: Role[] }) {
  const { user, ready } = useAuth()
  const { t } = useI18n()
  const location = useLocation()
  if (!ready) return <div className="flex min-h-screen items-center justify-center"><Spinner /></div>
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  if (roles && !roles.includes(user.role)) {
    return <Layout><EmptyState text={t('err.auth.forbidden')} /></Layout>
  }
  return <Layout>{children}</Layout>
}

function NotFound() {
  const { t } = useI18n()
  return <EmptyState text={t('err.not_found')} />
}

function AppRoutes() {
  const { user, ready } = useAuth()
  const staff: Role[] = ['admin', 'manager']
  return (
    <Routes>
      <Route path="/login" element={ready && user ? <Navigate to="/" replace /> : <Login />} />
      <Route path="/" element={<Protected><Dashboard /></Protected>} />
      <Route path="/inbox" element={<Protected><Inbox key={user?.id} /></Protected>} />
      <Route path="/knowledge" element={<Protected><Knowledge key={user?.id} /></Protected>} />
      <Route path="/demo" element={<Protected><Demo /></Protected>} />
      <Route path="/employees" element={<Protected roles={staff}><Employees /></Protected>} />
      <Route path="/employees/:id" element={<Protected><EmployeeDetail /></Protected>} />
      <Route path="/leave" element={<Protected><Leave /></Protected>} />
      <Route path="/onboarding" element={<Protected roles={staff}><ProcessList kind="onboarding" /></Protected>} />
      <Route path="/onboarding/new" element={<Protected roles={staff}><OnboardingNew /></Protected>} />
      <Route path="/onboarding/:id" element={<Protected><ProcessDetail kind="onboarding" /></Protected>} />
      <Route path="/offboarding" element={<Protected roles={staff}><ProcessList kind="offboarding" /></Protected>} />
      <Route path="/offboarding/new" element={<Protected roles={staff}><OffboardingNew /></Protected>} />
      <Route path="/offboarding/:id" element={<Protected><ProcessDetail kind="offboarding" /></Protected>} />
      <Route path="/assistant" element={<Protected><Assistant key={user?.id ?? 0} /></Protected>} />
      <Route path="/audit" element={<Protected roles={['admin']}><Audit /></Protected>} />
      <Route path="/settings" element={<Protected><Settings /></Protected>} />
      <Route path="*" element={<Protected><NotFound /></Protected>} />
    </Routes>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <I18nProvider>
        <UiProvider>
          <AuthProvider>
            <AppRoutes />
          </AuthProvider>
        </UiProvider>
      </I18nProvider>
    </BrowserRouter>
  )
}
