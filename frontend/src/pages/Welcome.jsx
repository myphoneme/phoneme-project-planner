import { useOutletContext } from 'react-router-dom'

const STEPS = [
  ['Idea', 'Describe your rough idea in your own words.'],
  ['Research & chat', 'The AI researches it, then talks it through with you until you agree.'],
  ['Understanding', 'You confirm a short written summary of what you are building.'],
  ['Features', 'The AI frames modules and features. You keep, change or remove any of them.'],
  ['Documents', 'PROJECT, PRD, TECHNICAL, TESTING and AI files, with version history.'],
  ['Deploy script', 'A ready deploy.sh for your server, built from the details you give.'],
]

export default function Welcome() {
  const { newProject } = useOutletContext()
  return (
    <div className="page">
      <section className="hero">
        <span className="eyebrow">Phoneme Project Planner</span>
        <h1>Turn an idea into a plan your team can build</h1>
        <p>Work through six guided steps. Stop at any point and pick up later from your project history.</p>
        <button className="btn primary lg" onClick={newProject}>Start a new project</button>
      </section>
      <ol className="step-cards">
        {STEPS.map(([t, d], i) => (
          <li key={t}>
            <span className="step-card-no">{i + 1}</span>
            <strong>{t}</strong>
            <span>{d}</span>
          </li>
        ))}
      </ol>
    </div>
  )
}
