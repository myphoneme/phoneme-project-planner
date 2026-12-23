import { useCallback, useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { Eye, EyeOff, ChevronUp, KeyRound, LogOut, Shield } from 'lucide-react'
import { api } from '../api'
import { useAuth } from '../auth'
import { Logo, Modal, Toggle } from '../components/Common'

export const STAGE_LABEL = {
  idea: 'Idea', discuss: 'Research & chat', align: 'Understanding', features: 'Features', documents: 'Documents', deploy: 'Deploy script',
}

function PasswordField({ label, value, onChange, autoComplete, error, id, hint }) {
  const [show, setShow] = useState(false)
  return (
    <div className={'field' + (error ? ' invalid' : '')}>
      <label htmlFor={id}>{label}</label>
      <div className="pw-wrap">
        <input id={id} type={show ? 'text' : 'password'} value={value} onChange={(e) => onChange(e.target.value)} autoComplete={autoComplete}
          aria-invalid={!!error} aria-describedby={`${id}-msg`} />
        <button type="button" className="pw-toggle" onClick={() => setShow(!show)} aria-label={show ? `Hide ${label.toLowerCase()}` : `Show ${label.toLowerCase()}`} aria-pressed={show}>
          {show ? <EyeOff size={18} aria-hidden="true" /> : <Eye size={18} aria-hidden="true" />}
        </button>
      </div>
      <span id={`${id}-msg`} className={error ? 'field-error' : 'hint'}>{error || hint}</span>
    </div>
  )
}

function ChangePassword({ onClose }) {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [touched, setTouched] = useState({})
  const [error, setError] = useState('')
  const [done, setDone] = useState(false)
  const [busy, setBusy] = useState(false)

  // sensitive text never outlives the dialog
  useEffect(() => () => { setCurrent(''); setNext(''); setConfirm('') }, [])

  const errs = {
    current: !current ? 'Enter your current password.' : '',
    next: next.length < 8 ? 'Use at least 8 characters.' : '',
    confirm: confirm !== next ? 'The two passwords do not match.' : '',
  }
  const show = (k) => (touched[k] || touched.all) && errs[k]
  const valid = !errs.current && !errs.next && !errs.confirm

  const save = async (e) => {
    e?.preventDefault()
    if (busy) return
    setTouched({ all: true })
    if (!valid) return
    setBusy(true)
    setError('')
    try {
      await api('/auth/change-password', { method: 'POST', body: { current_password: current, new_password: next } })
      setCurrent(''); setNext(''); setConfirm('')
      setDone(true)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal
      title="Change password"
      onClose={onClose}
      footer={
        done ? <button className="btn primary" onClick={onClose}>Close</button> : (
          <>
            <button type="button" className="btn" onClick={onClose}>Cancel</button>
            <button type="submit" form="pw-form" className="btn primary" disabled={busy}>{busy ? 'Saving…' : 'Save changes'}</button>
          </>
        )
      }
    >
      {done ? <div className="banner ok" role="status">Your password has been changed.</div> : (
        <form id="pw-form" onSubmit={save} className="stack" noValidate onBlur={(e) => setTouched((t) => ({ ...t, [e.target.id?.replace('pw-', '')]: true }))}>
          <PasswordField id="pw-current" label="Current password" value={current} onChange={setCurrent} autoComplete="current-password" error={show('current')} />
          <PasswordField id="pw-next" label="New password" value={next} onChange={setNext} autoComplete="new-password" error={show('next')} hint="At least 8 characters." />
          <PasswordField id="pw-confirm" label="Confirm new password" value={confirm} onChange={setConfirm} autoComplete="new-password" error={show('confirm')} />
          {error && <div className="banner bad" role="alert">{error}</div>}
        </form>
      )}
    </Modal>
  )
}

function AccountMenu({ user, onPassword, onLogout }) {
  const [open, setOpen] = useState(false)
  const btn = useRef(null)
  const panel = useRef(null)
  const nav = useNavigate()
  const close = useCallback((refocus = true) => { setOpen(false); if (refocus) btn.current?.focus() }, [])

  useEffect(() => {
    if (!open) return
    panel.current?.querySelector('[role=menuitem]')?.focus()
    const onDown = (e) => { if (!panel.current?.contains(e.target) && !btn.current?.contains(e.target)) close(false) }
    const onKey = (e) => {
      if (e.key === 'Escape') { e.preventDefault(); close() }
      const items = [...(panel.current?.querySelectorAll('[role=menuitem]') || [])]
      const i = items.indexOf(document.activeElement)
      if (e.key === 'ArrowDown') { e.preventDefault(); items[(i + 1) % items.length]?.focus() }
      if (e.key === 'ArrowUp') { e.preventDefault(); items[(i - 1 + items.length) % items.length]?.focus() }
      if (e.key === 'Tab') close(false)
    }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey) }
  }, [open, close])

  const pick = (fn) => () => { setOpen(false); fn() }
  return (
    <div className="account">
      {open && (
        <div className="account-panel" role="menu" aria-label="Account" ref={panel}>
          {user.is_admin && <button role="menuitem" className="menu-row" onClick={pick(() => nav('/admin'))}><Shield size={18} aria-hidden="true" /> Admin</button>}
          <button role="menuitem" className="menu-row" onClick={pick(onPassword)}><KeyRound size={18} aria-hidden="true" /> Change password</button>
          <div className="menu-sep" role="separator" />
          <button role="menuitem" className="menu-row danger" onClick={pick(onLogout)}><LogOut size={18} aria-hidden="true" /> Sign out</button>
        </div>
      )}
      <button ref={btn} className="account-btn" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)}>
        <span className="avatar">{(user.name || user.email).slice(0, 1).toUpperCase()}</span>
        <span className="account-id">
          <span className="account-name" title={user.email}>{user.name || user.email}</span>
          <span className="account-role">{user.is_admin ? 'Administrator' : 'Member'}</span>
        </span>
        <ChevronUp size={18} aria-hidden="true" className={'chev' + (open ? ' open' : '')} />
      </button>
    </div>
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

  const signOut = () => {
    if (window.plannerUnsaved && !window.confirm('You have unsaved changes in a document. Sign out and lose them?')) return
    logout()
  }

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
        <button className="btn new block" onClick={() => setCreating(true)}>+ New project</button>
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
        <AccountMenu user={user} onPassword={() => setShowPassword(true)} onLogout={signOut} />
      </aside>
      <main className="main">
        <Outlet context={{ reload, user, projects, newProject: () => setCreating(true) }} />
      </main>
      {creating && <NewProject onClose={() => setCreating(false)} onCreate={create} />}
      {showPassword && <ChangePassword onClose={() => setShowPassword(false)} />}
    </div>
  )
}
