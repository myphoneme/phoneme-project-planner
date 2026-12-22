import { useState } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import { Logo } from '../components/Common'

function Card({ title, subtitle, children }) {
  return (
    <div className="auth-screen">
      <aside className="auth-hero">
        <div className="brand light"><Logo size={34} /><div><b>PHONEME</b><span>Project Planner</span></div></div>
        <div>
          <h2>From a rough idea to a plan your team can build.</h2>
          <p>Research, discuss, frame features and generate your project documents, with the Phoneme AI running on your own servers.</p>
        </div>
        <small>Internal tool for Phoneme Solutions</small>
      </aside>
      <main className="auth-pane">
        <div className="auth-card">
          <h1>{title}</h1>
          {subtitle && <p className="muted">{subtitle}</p>}
          {children}
        </div>
      </main>
    </div>
  )
}

export function Login() {
  const { user, login } = useAuth()
  const nav = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  if (user) return <Navigate to="/" replace />

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await login(email, password)
      nav('/')
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card title="Sign in" subtitle="Use the account your administrator created for you.">
      <form onSubmit={submit} className="stack">
        <label className="field">Email
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required autoFocus />
        </label>
        <label className="field">Password
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
        </label>
        {error && <div className="banner bad" role="alert">{error}</div>}
        <button className="btn primary" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
        <Link to="/forgot" className="link">Forgot your password?</Link>
      </form>
    </Card>
  )
}

export function Forgot() {
  const [email, setEmail] = useState('')
  const [done, setDone] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const r = await api('/auth/forgot', { method: 'POST', body: { email } })
      setDone(r.message)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card title="Reset your password" subtitle="Enter your email and we will send you a link to choose a new password.">
      {done ? (
        <div className="stack">
          <div className="banner ok">{done}</div>
          <Link to="/login" className="link">Back to sign in</Link>
        </div>
      ) : (
        <form onSubmit={submit} className="stack">
          <label className="field">Email
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
          </label>
          {error && <div className="banner bad" role="alert">{error}</div>}
          <button className="btn primary" disabled={busy}>{busy ? 'Sending…' : 'Send reset link'}</button>
          <Link to="/login" className="link">Back to sign in</Link>
        </form>
      )}
    </Card>
  )
}

export function SetPassword() {
  const [params] = useSearchParams()
  const token = params.get('token') || ''
  const [password, setPassword] = useState('')
  const [again, setAgain] = useState('')
  const [error, setError] = useState('')
  const [done, setDone] = useState(false)
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    if (password !== again) return setError('The two passwords are not the same.')
    if (password.length < 8) return setError('Use at least 8 characters.')
    setBusy(true)
    setError('')
    try {
      await api('/auth/set-password', { method: 'POST', body: { token, password } })
      setDone(true)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  if (!token) return <Card title="Link not valid"><p className="muted">This link is missing its code. Open the link from your email again.</p></Card>

  return (
    <Card title="Choose your password" subtitle="At least 8 characters. Only you will know it.">
      {done ? (
        <div className="stack">
          <div className="banner ok">Your password is saved.</div>
          <Link to="/login" className="btn primary">Go to sign in</Link>
        </div>
      ) : (
        <form onSubmit={submit} className="stack">
          <label className="field">New password
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" required autoFocus />
          </label>
          <label className="field">Type it again
            <input type="password" value={again} onChange={(e) => setAgain(e.target.value)} autoComplete="new-password" required />
          </label>
          {error && <div className="banner bad" role="alert">{error}</div>}
          <button className="btn primary" disabled={busy}>{busy ? 'Saving…' : 'Save password'}</button>
        </form>
      )}
    </Card>
  )
}
