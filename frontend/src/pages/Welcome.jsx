import { useNavigate, useOutletContext } from 'react-router-dom'
import { ArrowRight, Blocks, ClipboardCheck, Files, Lightbulb, MessagesSquare, Terminal } from 'lucide-react'
import { STAGE_LABEL } from './Shell'

const STEPS = [
  [Lightbulb, 'Idea', 'Describe what you want to build and who it’s for.'],
  [MessagesSquare, 'Research & chat', 'Explore the AI’s research and clarify your requirements.'],
  [ClipboardCheck, 'Understanding', 'Review and confirm the project summary.'],
  [Blocks, 'Features', 'Keep, edit or remove suggested modules and features.'],
  [Files, 'Documents', 'Review project, PRD, technical, testing and AI files with version history.'],
  [Terminal, 'Deploy script', 'Get a deploy.sh script tailored to your server.'],
]

function Arrow() {
  return (
    <svg className="flow-arrow" width="40" height="24" viewBox="0 0 40 24" aria-hidden="true" focusable="false">
      <path d="M4 12h28M24 5l8 7-8 7" fill="none" stroke="#b8400c" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export default function Welcome() {
  const { newProject, projects = [] } = useOutletContext()
  const nav = useNavigate()
  // the list is already newest-first; a project is "unfinished" until it reaches the deploy step
  const resume = projects.find((p) => p.stage !== 'deploy')

  return (
    <div className="page wide">
      <section className="hero">
        <div>
          <h1>Turn an idea into a plan your team can build</h1>
          <p>Plan in six steps. Resume anytime from your project history.</p>
        </div>
        <button className="btn primary" onClick={newProject}>Start a new project</button>
      </section>

      <h2 className="section-title">How it works</h2>
      <ol className="step-cards">
        {STEPS.map(([Icon, title, text], i) => (
          <li key={title} className={`s${i + 1}`}>
            <div className="sc-head">
              <span className="sc-icon"><Icon size={24} strokeWidth={1.75} aria-hidden="true" /></span>
              <span className="sc-no">STEP {String(i + 1).padStart(2, '0')}</span>
            </div>
            <h3>{title}</h3>
            <p>{text}</p>
            {i < 5 && <Arrow />}
          </li>
        ))}
      </ol>

      {resume && (
        <section className="resume" aria-label="Continue where you left off">
          <div className="resume-text">
            <span className="resume-kicker">Continue where you left off</span>
            <strong className="resume-title">{resume.title}</strong>
            <span className="resume-meta">{resume.job_status === 'running' ? 'AI working…' : STAGE_LABEL[resume.stage]}</span>
          </div>
          <button className="btn primary" onClick={() => nav(`/p/${resume.id}`)}>
            Resume project <ArrowRight size={18} aria-hidden="true" />
          </button>
        </section>
      )}
    </div>
  )
}
