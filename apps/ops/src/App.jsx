import { useEffect, useState } from 'react'
import { apiHealth } from './api.js'
import './App.css'

/**
 * Stage 0 shell: ops desk frame + backend link check only.
 * The claims queue lands here in Stage 4 — no placeholder dashboard.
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
    <main className="desk">
      <header className="deskbar">
        <span className="wordmark">
          ClaimDesk <em>Ops</em>
        </span>
        <span className="deskbar-note">Claims queue arrives in Stage 4</span>
      </header>

      <section className="desk-empty">
        <h1>The morning queue, without the paper.</h1>
        <p>
          Every claim, sortable and filterable the way the desk actually works —
          with the policy, documents and history on one screen.
        </p>
      </section>

      <footer className="status-line" data-state={backend.state}>
        <span className="status-dot" aria-hidden="true" />
        Backend {backend.state === 'ok' ? 'connected' : backend.state}
        {backend.detail ? ` · ${backend.detail}` : ''}
      </footer>
    </main>
  )
}
