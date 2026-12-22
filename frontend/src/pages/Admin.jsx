import { useCallback, useEffect, useState } from 'react'
import { api, download, when } from '../api'

export default function Admin() {
  const [users, setUsers] = useState([])
  const [email, setEmail] = useState('')
  const [name, setName] = useState('')
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      setUsers(await api('/admin/users'))
    } catch (e) {
      setError(e.message)
    }
  }, [])
  useEffect(() => {
    load()
  }, [load])

  const run = async (fn, ok) => {
    setError('')
    setMsg('')
    try {
      const r = await fn()
      if (ok) setMsg(typeof ok === 'function' ? ok(r) : ok)
      await load()
    } catch (e) {
      setError(e.message)
    }
  }

  const create = (e) => {
    e.preventDefault()
    run(() => api('/admin/users', { method: 'POST', body: { email, name } }), (r) =>
      r.email_sent ? `Account created. A link to choose a password was sent to ${r.email}.` : 'Account created, but the email could not be sent. Use "Resend link" once email works.',
    ).then(() => {
      setEmail('')
      setName('')
    })
  }

  return (
    <div className="page">
      <h1>Administration</h1>
      <p className="muted">You create and deactivate accounts. You cannot see anyone's projects or passwords. People choose their own password from an emailed link.</p>
      {msg && <div className="banner ok" role="status">{msg}</div>}
      {error && <div className="banner bad" role="alert">{error}</div>}

      <section className="card">
        <h2>Create an account</h2>
        <form onSubmit={create} className="row">
          <label className="field grow">Email
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </label>
          <label className="field grow">Name
            <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Optional" />
          </label>
          <button className="btn primary">Create and email link</button>
        </form>
      </section>

      <section className="card">
        <h2>Accounts</h2>
        <table className="table">
          <thead><tr><th>Name</th><th>Email</th><th>Status</th><th>Created</th><th /></tr></thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id}>
                <td>{u.name}{u.is_admin && <span className="chip">Admin</span>}</td>
                <td>{u.email}</td>
                <td>
                  <span className={'chip ' + (u.is_active ? 'ok' : 'bad')}>{u.is_active ? 'Active' : 'Deactivated'}</span>
                  {!u.password_set && <span className="chip warn">Waiting for password</span>}
                </td>
                <td>{when(u.created_at)}</td>
                <td className="actions">
                  {!u.password_set && u.is_active && (
                    <button className="btn small" onClick={() => run(() => api(`/admin/users/${u.id}/resend-setup`, { method: 'POST' }), 'Link sent again.')}>Resend link</button>
                  )}
                  {u.is_active ? (
                    !u.is_admin && <button className="btn small" onClick={() => window.confirm(`Deactivate ${u.email}? They will be signed out and cannot sign in.`) && run(() => api(`/admin/users/${u.id}/deactivate`, { method: 'POST' }), 'Account deactivated.')}>Deactivate</button>
                  ) : (
                    <button className="btn small" onClick={() => run(() => api(`/admin/users/${u.id}/activate`, { method: 'POST' }), 'Account activated.')}>Activate</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="card">
        <h2>Database backup</h2>
        <p className="muted">Downloads a consistent copy of the whole database. Do this regularly and before updates.</p>
        <button className="btn" onClick={() => run(() => download('/admin/backup', `planner-backup-${new Date().toISOString().slice(0, 10)}.db`), 'Backup downloaded.')}>Download backup</button>
      </section>
    </div>
  )
}
