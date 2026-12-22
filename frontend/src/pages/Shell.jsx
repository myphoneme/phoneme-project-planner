import { useCallback, useEffect, useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import { Logo, Modal, Toggle } from '../components/Common'

export const STAGE_LABEL = {
  idea: 'Idea', discuss: 'Research & chat', align: 'Understanding', features: 'Features', documents: 'Documents', deploy: 'Deploy script',
}

function ChangePassword({ onClose }) {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [error, setError] = useState('')
  const [done, setDone] = useState(false)

  const save = async () => {
    setError('')
    try {
      await api('/auth/change-password', { method: 'POST', body: { current_password: current, new_password: next } })
      setDone(true)
    } catch (e) {
      setError(e.message)
    }
  }
  return (
    <Modal
      title="Change your password"
      onClose={onClose}
      footer={
        done ? <button className="btn primary" onClick={onClose}>Close</button> : (
          <>
            <button className="btn" onClick={onClose}>Cancel</button>
            <button className="btn primary" onClick={save} disabled={!current || next.length < 8}>Save password</button>
          </>
        )
      }
    >
      {done ? <div className="banner ok">Your password has been changed.</div> : (
        <>
          <label className="field">Current password
            <input type="password" value={current} onChange={(e) => setCurrent(e.target.value)} autoComplete="current-password" />
          </label>
          <label className="field">New password (at least 8 characters)
            <input type="password" value={next} onChange={(e) => setNext(e.target.value)} autoComplete="new-password" />
          </label>
          {error && <div className="banner bad" role="alert">{error}</div>}
        </>
      )}
    </Modal>
  )
}

function NewProject({ onClose, onCreate }) {
  const [title, setTitle] = useState('')
  const [competitors, setCompetitors] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e?.preventDefault()
    if (!title.trim() || busy) return
    setBusy(true)
    setError('')
    try {
      await onCreate({ title: title.trim(), research_competitors: competitors })
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }
  return (
    <Modal
      title="New project"
      onClose={onClose}
      footer={
        <>
          <button className="btn" onClick={onClose}>Cancel</button>
          <button className="btn primary" onClick={submit} disabled={!title.trim() || busy}>{busy ? 'Creating…' : 'Create project'}</button>
        </>
      }
    >
      <form onSubmit={submit} className="stack">
        <label className="field">Project name
          <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="For example: Sales follow-up tracker" maxLength={120} autoFocus />
        </label>
        <Toggle
          checked={competitors}
          onChange={setCompetitors}
          label="Research competitors"
          hint="Off by default. Switch it on only for products you plan to offer to outside customers. Internal tools do not need it."
        />
        {error && <div className="banner bad" role="alert">{error}</div>}
      </form>
    </Modal>
  )
}

export default function Shell() {
  const { user, logout } = useAuth()
  const nav = useNavigate()
  const [projects, setProjects] = useState([])
  const [showPassword, setShowPassword] = useState(false)

  const reload = useCallback(async () => {
    try {
      setProjects(await api('/projects'))
    } catch {
      /* the sign-in guard handles expired sessions */
    }
  }, [])

  useEffect(() => {
    reload()
  }, [reload])

  const [creating, setCreating] = useState(false)
  const create = async (body) => {
    const p = await api('/projects', { method: 'POST', body })
    await reload()
    setCreating(false)
    nav(`/p/${p.id}`)
  }

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand"><Logo /><div><b>PHONEME</b><span>Project Planner</span></div></div>
        <button className="btn primary block" onClick={() => setCreating(true)}>+ New project</button>
        <div className="side-label">Your projects</div>
        <nav className="history" aria-label="Your projects">
          {projects.length === 0 && <p className="side-empty">No projects yet. Start one with the button above.</p>}
          {projects.map((p) => (
            <NavLink key={p.id} to={`/p/${p.id}`} className={({ isActive }) => 'history-item' + (isActive ? ' active' : '')}>
              <span className="history-title">{p.title}</span>
              <span className="history-meta">
                {p.job_status === 'running' ? 'AI working…' : STAGE_LABEL[p.stage]}
                {p.copied_from ? ` · from ${p.copied_from}` : ''}
              </span>
            </NavLink>
          ))}
        </nav>
        <div className="account">
          <div className="account-row">
            <span className="avatar">{(user.name || user.email).slice(0, 1).toUpperCase()}</span>
            <div className="account-name" title={user.email}>{user.name || user.email}</div>
          </div>
          <div className="account-actions">
            {user.is_admin && <NavLink to="/admin" className="link">Admin</NavLink>}
            <button className="link" onClick={() => setShowPassword(true)}>Password</button>
            <button className="link" onClick={logout}>Sign out</button>
          </div>
        </div>
      </aside>
      <main className="main">
        <Outlet context={{ reload, user, newProject: () => setCreating(true) }} />
      </main>
      {creating && <NewProject onClose={() => setCreating(false)} onCreate={create} />}
      {showPassword && <ChangePassword onClose={() => setShowPassword(false)} />}
    </div>
  )
}
