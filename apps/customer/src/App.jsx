import { useEffect, useState } from 'react'
import { apiHealth } from './api.js'
import './App.css'

/**
 * Stage 0 shell: brand frame + backend link check only.
 * The guided filing journey lands here in Stage 5 — no placeholder dashboard.
 */
export default function App() {
  const [backend, setBackend] = useState({ state: 'checking' })

  useEffect(() => {
    let cancelled = false
    apiHealth()
      .then((h) => !cancelled && setBackend({ state: 'ok', detail: h.service }))
      .catch((e) => !cancelled && setBackend({ state: 'down', detail: e.message }))
    return () => {
      cancelled = true
    }
  }, [])

  return (
    <main className="shell">
      <header className="masthead">
        <span className="wordmark">ClaimDesk</span>
        <span className="masthead-tag">Motor claims, made bearable</span>
      </header>

      <section className="hero">
        <h1>Filing a claim should be the easy part of a bad day.</h1>
        <p>
          Tell us what happened, choose a garage, and follow your claim step by step.
          No phone queues, no guessing what we need from you.
        </p>
        <p className="hero-note">The claim journey arrives in Stage 5.</p>
      </section>

      <footer className="status-line" data-state={backend.state}>
        <span className="status-dot" aria-hidden="true" />
        Backend {backend.state === 'ok' ? 'connected' : backend.state}
        {backend.detail ? ` · ${backend.detail}` : ''}
      </footer>
    </main>
  )
}
