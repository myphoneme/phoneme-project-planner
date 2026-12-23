import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useOutletContext, useParams } from 'react-router-dom'
import { api, download, when } from '../api'
import { Markdown, Modal, Spinner, Toggle } from '../components/Common'

const STAGES = [
  { key: 'idea', label: 'Idea' },
  { key: 'discuss', label: 'Research & chat' },
  { key: 'align', label: 'Understanding' },
  { key: 'features', label: 'Features' },
  { key: 'documents', label: 'Documents' },
  { key: 'deploy', label: 'Deploy script' },
]
const stageIndex = (k) => Math.max(0, STAGES.findIndex((s) => s.key === k))
const HAND_EDITED = (e) => e.status === 409 && e.detail?.code === 'hand_edited'

export default function Project() {
  const { id } = useParams()
  const { reload } = useOutletContext()
  const nav = useNavigate()
  const [p, setP] = useState(null)
  const [tab, setTab] = useState(null)
  const [err, setErr] = useState('')
  const [sharing, setSharing] = useState(false)
  const [drafts, setDrafts] = useState({}) // unsaved document edits: { KIND: { text, version } }, kept while you move around
  const wasRunning = useRef(false)

  const load = useCallback(async () => {
    try {
      const d = await api(`/projects/${id}`)
      setP(d)
      return d
    } catch (e) {
      setErr(e.message)
      return null
    }
  }, [id])

  useEffect(() => {
    setP(null)
    setTab(null)
    setErr('')
    setDrafts({})
    wasRunning.current = false
    load().then((d) => d && setTab(d.stage))
  }, [id, load])

  const running = p?.job.status === 'running'
  const hasDrafts = Object.keys(drafts).length > 0
  useEffect(() => {
    window.plannerUnsaved = hasDrafts // read by Sign out in the sidebar
    return () => { window.plannerUnsaved = false }
  }, [hasDrafts])
  useEffect(() => {
    if (!hasDrafts) return
    const warn = (e) => { e.preventDefault(); e.returnValue = '' }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [hasDrafts])
  useEffect(() => {
    if (!running) return
    const t = setInterval(load, 2500)
    return () => clearInterval(t)
  }, [running, load])

  // when the AI finishes, show the stage it produced
  useEffect(() => {
    if (wasRunning.current && !running && p) {
      setTab(p.stage)
      reload()
    }
    wasRunning.current = running
  }, [running, p, reload])

  /** Calls a project endpoint, keeps the returned project, and reports errors in the banner. */
  const act = useCallback(
    async (path, body, method = 'POST') => {
      setErr('')
      try {
        const d = await api(`/projects/${id}${path}`, { method, body })
        if (d && d.id === Number(id) && d.stage) setP(d)
        return d
      } catch (e) {
        if (!HAND_EDITED(e)) setErr(e.message)
        throw e
      }
    },
    [id],
  )

  if (err && !p) return <div className="page"><div className="banner bad">{err}</div></div>
  if (!p || !tab) return <div className="page muted">Loading…</div>

  const reached = stageIndex(p.stage)
  const allDocs = ['PROJECT', 'PRD', 'TECHNICAL', 'TESTING', 'AI'].every((k) => p.documents.some((d) => d.kind === k))
  const props = { p, act, running, setTab, setErr, reload, drafts, setDrafts }

  const rename = async (title) => {
    if (title.trim() && title !== p.title) {
      await act('', { title }, 'PATCH').catch(() => {})
      reload()
    }
  }
  const remove = async () => {
    if (!window.confirm(`Delete "${p.title}" for good? This cannot be undone.`)) return
    await act('', undefined, 'DELETE').catch(() => {})
    await reload()
    nav('/')
  }

  return (
    <div className="page">
      <header className="project-head">
        <div className="grow">
          <input className="title-input" defaultValue={p.title} key={p.title} aria-label="Project title" onBlur={(e) => rename(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
          {p.copied_from && <div className="muted small">Copied from {p.copied_from} on {when(p.copied_at)}. Changes here never affect the original.</div>}
        </div>
      </header>

      <nav className="stepper" aria-label="Stages">
        {STAGES.map((s, i) => (
          <button key={s.key} className={'step' + (tab === s.key ? ' current' : '') + (i < reached ? ' done' : '')} disabled={i > reached && !(s.key === 'deploy' && allDocs)} onClick={() => setTab(s.key)} aria-current={tab === s.key ? 'step' : undefined}>
            <span className="step-no">{i < reached ? '✓' : i + 1}</span><span className="step-label">{s.label}</span>
          </button>
        ))}
        <span className="step-actions">
          <button className="btn small" onClick={() => setSharing(true)} disabled={running}>Share a copy</button>
          <button className="btn small danger" onClick={remove} disabled={running}>Delete</button>
        </span>
      </nav>

      {running && (
        <div className="banner working" role="status">
          <Spinner /> <strong>{p.job.label || 'The AI is working'}</strong>
          <span className="muted"> · The AI answers one thing at a time, so this can take a few minutes. You can leave this page and come back.</span>
        </div>
      )}
      {!running && p.job.status === 'error' && <div className="banner bad" role="alert">{p.job.error}</div>}
      {err && <div className="banner bad" role="alert">{err}</div>}

      {tab === 'idea' && <IdeaStage {...props} />}
      {tab === 'discuss' && <DiscussStage {...props} />}
      {tab === 'align' && <AlignStage {...props} />}
      {tab === 'features' && <FeaturesStage {...props} />}
      {tab === 'documents' && <DocumentsStage {...props} />}
      {tab === 'deploy' && <DeployStage {...props} />}

      {sharing && <ShareModal p={p} act={act} onClose={() => setSharing(false)} />}
    </div>
  )
}

/* ------------------------------------------------------------------ share */

function ShareModal({ p, act, onClose }) {
  const [email, setEmail] = useState('')
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')
  const send = async () => {
    setError('')
    try {
      const r = await act('/share', { email })
      setMsg(`${r.shared_with} now has their own copy of "${p.title}".`)
    } catch (e) {
      setError(e.message)
    }
  }
  return (
    <Modal
      title="Share a copy"
      onClose={onClose}
      footer={msg ? <button className="btn primary" onClick={onClose}>Done</button> : (
        <>
          <button className="btn" onClick={onClose}>Cancel</button>
          <button className="btn primary" onClick={send} disabled={!email.includes('@')}>Send copy</button>
        </>
      )}
    >
      {msg ? <div className="banner ok">{msg}</div> : (
        <>
          <p className="muted">The other person gets their own independent copy of everything: the discussion, research, features and documents. Nothing they change reaches your project.</p>
          <label className="field">Their email
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoFocus />
          </label>
          {error && <div className="banner bad" role="alert">{error}</div>}
        </>
      )}
    </Modal>
  )
}

/* ------------------------------------------------------------------ 1 idea */

function IdeaStage({ p, act, running, setTab, reload }) {
  const [idea, setIdea] = useState(p.idea)
  const hasResearch = !!p.research
  const go = async () => {
    try {
      await act('/idea', { idea })
      reload() // the sidebar shows the new project title
      await act('/research')
    } catch { /* shown in the banner */ }
  }
  return (
    <section className="card">
      <h2>Describe your idea</h2>
      <p className="muted">Write it the way you would explain it to a colleague. It does not need to be complete: who is it for, what problem does it solve, and what should it do? The AI will research it and then ask you questions.</p>
      <textarea className="big" rows={9} value={idea} onChange={(e) => setIdea(e.target.value)} placeholder="For example: A simple app for a small clinic to manage patient appointments…" aria-label="Your idea" />
      <div className="option-box">
        <Toggle
          checked={p.research_competitors}
          disabled={running}
          onChange={(v) => act('', { research_competitors: v }, 'PATCH').catch(() => {})}
          label="Research competitors"
          hint="Off by default. Switch it on only for products you plan to offer to outside customers. Internal tools do not need it."
        />
      </div>
      <div className="row end">
        {hasResearch && <button className="btn" onClick={() => setTab('discuss')}>Skip to the discussion</button>}
        <button className="btn primary" onClick={go} disabled={running || idea.trim().length < 15}>{hasResearch ? 'Research again' : 'Research my idea'}</button>
      </div>
      {hasResearch && <p className="muted small">Researching again replaces the research notes. Your chat stays.</p>}
    </section>
  )
}

/* ------------------------------------------------------------------ 2 discuss */

function DiscussStage({ p, act, running, setTab }) {
  const [text, setText] = useState('')
  const [side, setSide] = useState('research')
  const end = useRef(null)
  const [sug, setSug] = useState({ status: 'none', text: '' }) // the AI's suggested reply for the box
  const [accepted, setAccepted] = useState(null) // the suggestion text that was put into the box
  useEffect(() => {
    end.current?.scrollIntoView?.({ block: 'end' })
  }, [p.messages.length, running])

  // After each AI message, ask for a suggested reply and wait for it (the server stops it if real work starts)
  const last = p.messages[p.messages.length - 1]
  const wantSuggestion = !!p.research && !running && last?.role === 'assistant'
  useEffect(() => {
    if (!wantSuggestion) { setSug({ status: 'none', text: '' }); return undefined }
    let stop = false
    const base = `/projects/${p.id}/suggestion`
    ;(async () => {
      try {
        let s = await api(base, { method: 'POST' })
        while (!stop && s.status === 'working') {
          await new Promise((r) => setTimeout(r, 2500))
          if (stop) return
          s = await api(base)
        }
        if (!stop && s.message_id === last.id) setSug(s)
      } catch { /* a suggestion is optional */ }
    })()
    return () => { stop = true }
  }, [wantSuggestion, last?.id, p.id]) // eslint-disable-line react-hooks/exhaustive-deps

  const showGhost = sug.status === 'ready' && !text && !!sug.text
  const dismiss = () => {
    setSug({ status: 'none', text: '' })
    api(`/projects/${p.id}/suggestion`, { method: 'DELETE' }).catch(() => {})
  }
  const accept = () => {
    setText(sug.text)
    setAccepted(sug.text)
    setSug({ status: 'none', text: '' })
    box.current?.focus()
  }
  const box = useRef(null)
  const ghost = useRef(null)
  // the box grows to fit your text or the draft (up to a limit), so nothing is cut off
  useEffect(() => {
    const el = box.current
    if (!el) return
    el.style.height = 'auto'
    const need = Math.max(el.scrollHeight, showGhost ? (ghost.current?.scrollHeight || 0) + 4 : 0)
    el.style.height = Math.min(need, 240) + 'px'
  }, [text, showGhost, sug.text])
  const onKeyDown = (e) => {
    if (e.key === 'Tab' && !e.shiftKey && showGhost) { e.preventDefault(); accept(); return }
    if (e.key === 'Escape' && showGhost) { e.preventDefault(); dismiss(); return }
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() }
  }
  const onChange = (v) => {
    if (sug.status === 'working' || (sug.status === 'ready' && v)) dismiss() // typing your own reply wins
    setText(v)
  }

  const send = async () => {
    const t = text.trim()
    if (!t || running) return
    const unchanged = accepted !== null && t === accepted.trim()
    setText('')
    setAccepted(null)
    try {
      await act('/messages', { content: t, suggested: unchanged })
    } catch {
      setText(t)
    }
  }
  const align = async () => {
    try {
      await act('/align/start')
      setTab('align')
    } catch { /* banner */ }
  }

  return (
    <div className="two-col">
      <section className="card chat-card">
        <h2>Discussion</h2>
        <div className="chat" aria-live="polite">
          {p.messages.length === 0 && <p className="muted">Run the research from the Idea step and the AI will start the conversation.</p>}
          {p.messages.map((m) => (
            <div key={m.id} className={'msg ' + m.role}>
              <div className="msg-who">{m.role === 'user' ? m.author_name || 'You' : 'Planner AI'}</div>
              <Markdown>{m.content}</Markdown>
            </div>
          ))}
          {running && <div className="msg assistant typing"><Spinner /> {p.job.label || 'Thinking…'}</div>}
          <div ref={end} />
        </div>
        <div className="composer">
          <div className="compose-box">
            <textarea ref={box} rows={2} value={text} onChange={(e) => onChange(e.target.value)} aria-label="Your message" disabled={!p.research}
              placeholder={showGhost ? '' : sug.status === 'working' ? 'Writing a suggested reply… you can type your own instead.' : 'Answer the questions, correct the AI, or add detail…'}
              aria-describedby="sug-hint" onKeyDown={onKeyDown} />
            {showGhost && <div className="ghost" ref={ghost} aria-hidden="true">{sug.text}</div>}
          </div>
          <button className="btn primary" onClick={send} disabled={running || !text.trim()}>Send</button>
        </div>
        <div id="sug-hint" className="sug-hint" aria-live="polite">
          {showGhost ? (
            <>
              <span>{sug.proposal ? 'AI proposal. For open questions the AI guesses an answer, so it is your decision. Change it if it is wrong.' : 'AI draft built from what you already told it. Check it.'}</span>
              <button type="button" className="chip-btn" onClick={accept}>Use suggestion <kbd>Tab</kbd></button>
              <button type="button" className="chip-btn quiet" onClick={dismiss}>Dismiss <kbd>Esc</kbd></button>
            </>
          ) : accepted !== null && text.trim() === accepted.trim() ? (
            <span>AI draft added. Edit it if needed, then press Enter to send. Sent unchanged, it counts as an AI suggestion, not your own words.</span>
          ) : null}
        </div>
        <div className="row end">
          <button className="btn primary" onClick={align} disabled={running || !p.messages.some((m) => m.role === 'user')}>Next: write our shared understanding →</button>
        </div>
      </section>
      <section className="card side-card">
        <div className="tabs">
          <button className={'tab' + (side === 'research' ? ' on' : '')} onClick={() => setSide('research')}>Research</button>
          <button className={'tab' + (side === 'idea' ? ' on' : '')} onClick={() => setSide('idea')}>Your idea</button>
        </div>
        {side === 'research' ? <Markdown>{p.research || '_No research yet._'}</Markdown> : <p className="pre">{p.idea}</p>}
      </section>
    </div>
  )
}

/* ------------------------------------------------------------------ 3 align */

function AlignStage({ p, act, running, setTab }) {
  const [text, setText] = useState(p.summary)
  useEffect(() => setText(p.summary), [p.summary])
  const confirm = async () => {
    try {
      await act('/align/confirm', { summary: text })
      if (p.features.length === 0) await act('/features/frame', { replace: true })
      setTab('features')
    } catch { /* banner */ }
  }
  const back = async () => {
    try {
      await act('/stage', { stage: 'discuss' })
      setTab('discuss')
    } catch { /* banner */ }
  }
  const rewrite = () => act('/align/start').catch(() => {})
  return (
    <section className="card">
      <h2>Our shared understanding</h2>
      <p className="muted">This is what the AI understood from your idea and the discussion. <strong>Read every line.</strong> A small AI model sometimes adds things you never said or leaves things out. Correct anything that is wrong or missing. When it matches what you mean, confirm it and the AI will frame the features from it.</p>
      <textarea className="big mono" rows={18} value={text} onChange={(e) => setText(e.target.value)} aria-label="Shared understanding" />
      <div className="row end">
        <button className="btn" onClick={back} disabled={running}>← Back to the discussion</button>
        <button className="btn" onClick={rewrite} disabled={running}>Write it again</button>
        <button className="btn primary" onClick={confirm} disabled={running || text.trim().length < 10}>
          {p.features.length ? 'Confirm and review features →' : 'Confirm and frame the features →'}
        </button>
      </div>
    </section>
  )
}

/* ------------------------------------------------------------------ 4 features */

function FeatureRow({ f, act, disabled }) {
  const [v, setV] = useState(f)
  useEffect(() => setV(f), [f])
  const save = (patch) => {
    if (Object.keys(patch).every((k) => patch[k] === f[k])) return
    act(`/features/${f.id}`, patch, 'PATCH').catch(() => {})
  }
  const field = (key, label, extra = {}) => (
    <label className="ffield">
      <span>{label}</span>
      <input value={v[key]} disabled={disabled} aria-label={`${label} of ${f.code}`} onChange={(e) => setV({ ...v, [key]: e.target.value })} onBlur={() => save({ [key]: v[key] })} {...extra} />
    </label>
  )
  return (
    <div className="fcard">
      <div className="fcard-top">
        <span className="code">{f.code}</span>
        {field('name', 'Feature')}
        {field('module', 'Module')}
      </div>
      <label className="ffield">
        <span>What it does</span>
        <textarea rows={2} value={v.description} disabled={disabled} aria-label={`Description of ${f.code}`} onChange={(e) => setV({ ...v, description: e.target.value })} onBlur={() => save({ description: v.description })} />
      </label>
      <div className="fcard-bottom">
        <label className="ffield inline">
          <span>Source</span>
          <select value={v.source} disabled={disabled} aria-label={`Source of ${f.code}`} onChange={(e) => { setV({ ...v, source: e.target.value }); save({ source: e.target.value }) }}>
            <option value="user">User idea</option>
            <option value="ai">AI suggestion</option>
          </select>
        </label>
        <button className="btn small danger" disabled={disabled} onClick={() => act(`/features/${f.id}`, undefined, 'DELETE').catch(() => {})} aria-label={`Remove ${f.name}`}>Remove</button>
      </div>
    </div>
  )
}

function FeaturesStage({ p, act, running, setTab }) {
  const [nf, setNf] = useState({ module: '', name: '', description: '', source: 'user' })
  const add = async () => {
    try {
      await act('/features', nf)
      setNf({ module: nf.module, name: '', description: '', source: 'user' })
    } catch { /* banner */ }
  }
  const reframe = () => {
    if (window.confirm('Frame the features again? This replaces the current list, including your edits.')) act('/features/frame', { replace: true }).catch(() => {})
  }
  const confirm = async () => {
    try {
      await act('/features/confirm')
    } catch { /* banner */ }
  }
  const nUser = p.features.filter((f) => f.source === 'user').length
  return (
    <section className="card">
      <h2>Features</h2>
      {p.features.length === 0 ? (
        <>
          <p className="muted">No features yet. The AI can frame them from the shared understanding, or you can add them by hand.</p>
          <div className="row"><button className="btn primary" onClick={() => act('/features/frame', { replace: true }).catch(() => {})} disabled={running}>Frame the features</button></div>
        </>
      ) : (
        <p className="muted">Change, remove or add anything. <strong>{nUser}</strong> of {p.features.length} came from you; the rest are AI suggestions. The source is recorded in the documents. IDs (R01…) never change, even when others are removed.</p>
      )}
      {p.features.length > 0 && (
        <div className="fcards">{p.features.map((f) => <FeatureRow key={f.id} f={f} act={act} disabled={running} />)}</div>
      )}
      <h3>Add a feature</h3>
      <div className="row">
        <input placeholder="Module" value={nf.module} onChange={(e) => setNf({ ...nf, module: e.target.value })} aria-label="New feature module" />
        <input className="grow" placeholder="Feature name" value={nf.name} onChange={(e) => setNf({ ...nf, name: e.target.value })} aria-label="New feature name" />
        <input className="grow" placeholder="What it does" value={nf.description} onChange={(e) => setNf({ ...nf, description: e.target.value })} aria-label="New feature description" />
        <select value={nf.source} onChange={(e) => setNf({ ...nf, source: e.target.value })} aria-label="New feature source">
          <option value="user">User idea</option>
          <option value="ai">AI suggestion</option>
        </select>
        <button className="btn" onClick={add} disabled={running || !nf.name.trim()}>Add</button>
      </div>
      <div className="row end top-gap">
        <button className="btn" onClick={() => setTab('align')}>← Understanding</button>
        {p.features.length > 0 && <button className="btn" onClick={reframe} disabled={running}>Frame again</button>}
        <button className="btn primary" onClick={confirm} disabled={running || p.features.length === 0}>
          {p.stage === 'features' ? 'Confirm features and continue →' : 'Re-check and continue →'}
        </button>
      </div>
    </section>
  )
}

/* ------------------------------------------------------------------ 5 documents */

const DOCS = [
  ['PROJECT', 'PROJECT.md'], ['PRD', 'PRD.md'], ['TECHNICAL', 'TECHNICAL.md'], ['TESTING', 'TESTING.md'], ['AI', 'AI.md'],
]

function DocumentsStage({ p, act, running, setTab, drafts, setDrafts }) {
  const [kind, setKind] = useState('PROJECT')
  const [notes, setNotes] = useState(p.stack_notes)
  const have = Object.fromEntries(p.documents.map((d) => [d.kind, d]))
  const anyDocs = DOCS.some(([k]) => have[k])
  const outdated = DOCS.filter(([k]) => have[k]?.outdated)
  const missing = DOCS.filter(([k]) => !have[k])
  const needsDb = p.db_proposal === 'postgres' && !p.db_choice
  const chosenDb = p.db_choice || (p.db_proposal === 'postgres' ? '' : 'sqlite')

  const generate = async (body) => {
    try {
      await act('/documents/generate', body)
    } catch (e) {
      if (HAND_EDITED(e) && window.confirm(`${e.detail.message}\n\nReplace them?`)) {
        await act('/documents/generate', { ...body, overwrite_edited: true }).catch(() => {})
      }
    }
  }

  return (
    <div className="stack">
      <section className="card">
        <h2>Database and stack</h2>
        <p className="muted">Every project starts from the Phoneme default: FastAPI, React with Vite, SQLite, systemd and nginx, no Docker.</p>
        {p.db_proposal && (
          <div className={'banner ' + (needsDb ? 'warn' : 'info')}>
            <strong>AI proposal: {p.db_proposal === 'postgres' ? 'PostgreSQL' : 'SQLite'}.</strong> {p.db_reason}
          </div>
        )}
        <div className="row">
          <label className="radio"><input type="radio" name="db" checked={chosenDb === 'sqlite'} onChange={() => act('', { db_choice: 'sqlite' }, 'PATCH').catch(() => {})} disabled={running} /> SQLite (default)</label>
          <label className="radio"><input type="radio" name="db" checked={chosenDb === 'postgres'} onChange={() => act('', { db_choice: 'postgres' }, 'PATCH').catch(() => {})} disabled={running} /> PostgreSQL (large projects)</label>
        </div>
        {needsDb && <p className="small warn-text">Please confirm the database before writing the documents.</p>}
        <label className="field">Other changes to the default stack (optional)
          <textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} onBlur={() => notes !== p.stack_notes && act('', { stack_notes: notes }, 'PATCH').catch(() => {})} placeholder="For example: use Redis for the job queue." />
        </label>
      </section>

      {!anyDocs ? (
        <section className="card">
          <h2>Write the documents</h2>
          <p className="muted">The AI writes PROJECT, PRD, TECHNICAL, TESTING and AI in that order. With the current model it takes several minutes.</p>
          <div className="row"><button className="btn primary" onClick={() => generate({})} disabled={running || needsDb}>Write all five documents</button></div>
        </section>
      ) : (
        <>
          {outdated.length > 0 && (
            <div className="banner warn">
              <strong>Out of date: {outdated.map(([, f]) => f).join(', ')}.</strong> The idea, understanding, features or stack changed after they were written.
              <button className="btn small" onClick={() => generate({ only_outdated: true })} disabled={running || needsDb}>Regenerate out-of-date documents</button>
            </div>
          )}
          {missing.length > 0 && !running && (
            <div className="banner info">Not written yet: {missing.map(([, f]) => f).join(', ')}.
              <button className="btn small" onClick={() => generate({ only_outdated: true })} disabled={needsDb}>Write them</button></div>
          )}
          <section className="card">
            <div className="row between">
              <div className="tabs">
                {DOCS.map(([k, f]) => (
                  <button key={k} className={'tab' + (kind === k ? ' on' : '')} onClick={() => setKind(k)} disabled={!have[k]}>
                    {f}{have[k]?.outdated && <span className="dot warn" title="Out of date" />}{have[k]?.hand_edited && <span className="dot" title="Edited by hand" />}{drafts[k] && <span className="chip warn">Unsaved</span>}
                  </button>
                ))}
              </div>
              <button className="btn" onClick={() => download(`/projects/${p.id}/export`, 'planning-documents.zip').catch(() => {})}>Download all (.zip)</button>
            </div>
            {have[kind] && <DocViewer key={kind} p={p} kind={kind} act={act} running={running} generate={generate} needsDb={needsDb} drafts={drafts} setDrafts={setDrafts} />}
          </section>
          {DOCS.every(([k]) => have[k]) && (
            <div className="row end top-gap"><button className="btn primary" onClick={() => setTab('deploy')}>Next: the deploy script →</button></div>
          )}
        </>
      )}
    </div>
  )
}

function DocViewer({ p, kind, act, running, generate, needsDb, drafts, setDrafts }) {
  const meta = p.documents.find((d) => d.kind === kind)
  const [doc, setDoc] = useState(null)
  const [text, setText] = useState('')
  const [mode, setMode] = useState(drafts[kind] ? 'edit' : 'preview')
  const [viewing, setViewing] = useState(null)
  const [error, setError] = useState('')

  const clearDraft = () => setDrafts((x) => { const { [kind]: _gone, ...rest } = x; return rest })
  const fetchDoc = useCallback(async () => {
    try {
      const d = await api(`/projects/${p.id}/documents/${kind}`)
      setDoc(d)
      setViewing(null)
      // bring back an unsaved edit, but only if it was made on this same version
      const keep = drafts[kind] && drafts[kind].version === d.version ? drafts[kind].text : null
      if (!keep) clearDraft()
      setText(keep ?? d.content)
    } catch (e) {
      setError(e.message)
    }
  }, [p.id, kind]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { fetchDoc() }, [fetchDoc, meta?.version])

  if (!doc) return <p className="muted">{error || 'Loading…'}</p>
  const dirty = text !== doc.content
  const save = async () => {
    setError('')
    try {
      const d = await api(`/projects/${p.id}/documents/${kind}`, { method: 'PUT', body: { content: text } })
      setDoc(d)
      setText(d.content)
      clearDraft()
      await act('', {}, 'PATCH').catch(() => {})
    } catch (e) {
      setError(e.message)
    }
  }
  const openVersion = async (v) => {
    if (!v) return setViewing(null)
    const d = await api(`/projects/${p.id}/documents/${kind}/versions/${v}`)
    setViewing(d)
  }
  const restore = async () => {
    if (!window.confirm(`Make version ${viewing.version} the current ${doc.filename}? The current text stays in the history.`)) return
    const d = await api(`/projects/${p.id}/documents/${kind}/restore`, { method: 'POST', body: { version: viewing.version } })
    setDoc(d); setText(d.content); clearDraft(); setViewing(null); await act('', {}, 'PATCH').catch(() => {})
  }
  const shown = viewing ? viewing.content : text
  const edit = (v) => {
    setText(v)
    setDrafts((x) => (v === doc.content ? (({ [kind]: _g, ...r }) => r)(x) : { ...x, [kind]: { text: v, version: doc.version } }))
  }
  const regenerate = () => {
    if (dirty && !window.confirm('You have unsaved changes in this file. Regenerating replaces them and they cannot be recovered. Continue?')) return
    generate({ kinds: [kind] })
  }

  return (
    <div className="stack">
      <div className="row between">
        <div className="row">
          <div className="seg" role="group" aria-label="View">
            <button className={mode === 'preview' ? 'on' : ''} onClick={() => setMode('preview')}>Preview</button>
            <button className={mode === 'edit' ? 'on' : ''} onClick={() => setMode('edit')} disabled={!!viewing}>Edit</button>
          </div>
          <label className="inline">Version
            <select value={viewing?.version ?? ''} onChange={(e) => openVersion(e.target.value ? Number(e.target.value) : null)}>
              <option value="">Current (v{doc.version})</option>
              {doc.versions.filter((v) => v.version !== doc.version).map((v) => (
                <option key={v.version} value={v.version}>v{v.version} · {v.reason} · {when(v.created_at)}</option>
              ))}
            </select>
          </label>
        </div>
        <div className="row">
          {viewing && <button className="btn" onClick={restore}>Restore v{viewing.version}</button>}
          {!viewing && dirty && <span className="chip warn">Unsaved changes</span>}
          {!viewing && <button className="btn primary" onClick={save} disabled={!dirty}>Save my changes</button>}
          <button className="btn" onClick={regenerate} disabled={running || needsDb}>Regenerate</button>
        </div>
      </div>
      {error && <div className="banner bad" role="alert">{error}</div>}
      {doc.outdated && <div className="banner warn small">This document may be out of date.</div>}
      {mode === 'edit' && !viewing ? (
        <textarea className="big mono" rows={26} value={text} onChange={(e) => edit(e.target.value)} aria-label={`Edit ${doc.filename}`} />
      ) : (
        <div className="doc-view"><Markdown>{shown}</Markdown></div>
      )}
    </div>
  )
}

/* ------------------------------------------------------------------ 6 deploy */

function DeployStage({ p, act, running }) {
  const [fields, setFields] = useState([])
  const [cfg, setCfg] = useState({})
  const [missing, setMissing] = useState([])
  const [script, setScript] = useState('')
  const [copied, setCopied] = useState(false)
  const [error, setError] = useState('')
  const hasScript = p.documents.some((d) => d.kind === 'DEPLOY')
  const stale = !!p.documents.find((d) => d.kind === 'DEPLOY')?.outdated
  const allDocs = DOCS.every(([k]) => p.documents.some((d) => d.kind === k))

  useEffect(() => {
    api('/deploy/fields').then((f) => {
      setFields(f)
      setCfg({ ...Object.fromEntries(f.map((x) => [x.key, x.default])), ...p.deploy_config })
    }).catch((e) => setError(e.message))
  }, [p.deploy_config])

  useEffect(() => {
    if (hasScript) api(`/projects/${p.id}/documents/DEPLOY`).then((d) => setScript(d.content)).catch(() => {})
  }, [hasScript, p.id, p.documents])

  const generate = async () => {
    setError(''); setMissing([])
    try {
      await act('/deploy-config', { config: cfg }, 'PUT')
      await act('/deploy/generate')
    } catch (e) {
      if (e.detail?.code === 'missing') setMissing(e.detail.fields)  // the page banner already shows the message
    }
  }
  const copy = async () => {
    await navigator.clipboard.writeText(script)
    setCopied(true); setTimeout(() => setCopied(false), 1500)
  }
  const save = () => {
    const url = URL.createObjectURL(new Blob([script], { type: 'text/x-shellscript' }))
    const a = document.createElement('a'); a.href = url; a.download = 'deploy.sh'; a.click(); URL.revokeObjectURL(url)
  }

  if (!allDocs) return <section className="card"><h2>Deploy script</h2><p className="muted">Write all five planning documents first. The deploy script is the last step, once the project is ready for deployment.</p></section>

  return (
    <div className="stack">
      <section className="card">
        <h2>Deploy script</h2>
        <p className="muted">Answer these about the server. I cannot guess them. The script pulls from GitHub, updates the backend, runs migrations, restarts the service, rebuilds the frontend, reloads nginx and checks that the app answers.</p>
        <div className="form-grid">
          {fields.map((f) => (
            <label key={f.key} className={'field' + (missing.includes(f.key) ? ' invalid' : '')}>
              <span>{f.label}{(f.required === true || f.required === (p.db_choice || p.db_proposal || 'sqlite')) && <span className="req"> *</span>}</span>
              {f.kind === 'yesno' ? (
                <select value={cfg[f.key] || 'yes'} onChange={(e) => setCfg({ ...cfg, [f.key]: e.target.value })}>
                  <option value="yes">Yes</option><option value="no">No</option>
                </select>
              ) : (
                <input value={cfg[f.key] || ''} onChange={(e) => setCfg({ ...cfg, [f.key]: e.target.value })} />
              )}
              <span className="hint">{f.help}</span>
            </label>
          ))}
        </div>
        {error && <div className="banner bad" role="alert">{error}</div>}
        <div className="row end"><button className="btn primary" onClick={generate} disabled={running}>{hasScript ? 'Generate again' : 'Generate deploy.sh'}</button></div>
      </section>
      {hasScript && (
        <section className="card">
          <div className="row between">
            <h2>deploy.sh</h2>
            <div className="row"><button className="btn" onClick={copy} disabled={stale}>{copied ? 'Copied' : 'Copy'}</button><button className="btn" onClick={save} disabled={stale}>Download</button></div>
          </div>
          {stale && (
            <div className="banner warn" role="alert">
              The database or stack changed after this script was written, so it may back up or migrate the wrong database. Do not use it. Check the settings above and choose "Generate again".
            </div>
          )}
          <p className="muted small">On the server: <code>chmod +x deploy.sh && ./deploy.sh</code>. It is also included in the .zip from the Documents step (an out-of-date script is left out).</p>
          <pre className="script">{script}</pre>
        </section>
      )}
    </div>
  )
}
