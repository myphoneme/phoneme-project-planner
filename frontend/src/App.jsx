import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import Shell from './pages/Shell'
import Welcome from './pages/Welcome'
import Project from './pages/Project'
import Admin from './pages/Admin'
import { Forgot, Login, SetPassword } from './pages/Public'

function Protected({ children, admin = false }) {
  const { user, loading } = useAuth()
  if (loading) return <div className="center-screen muted">Loading…</div>
  if (!user) return <Navigate to="/login" replace />
  if (admin && !user.is_admin) return <Navigate to="/" replace />
  return children
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/forgot" element={<Forgot />} />
      <Route path="/set-password" element={<SetPassword />} />
      <Route path="/" element={<Protected><Shell /></Protected>}>
        <Route index element={<Welcome />} />
        <Route path="p/:id" element={<Project />} />
        <Route path="admin" element={<Protected admin><Admin /></Protected>} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
