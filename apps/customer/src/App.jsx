import { useEffect, useState } from 'react'
import { fetchHealth } from './api.js'
import FileClaim from './components/FileClaim.jsx'
import TrackClaim from './components/TrackClaim.jsx'
import './App.css'

export default function App() {
  const [view, setView] = useState('home') // home | file | track
  const [trackId, setTrackId] = useState('')
  const [backendOk, setBackendOk] = useState(true)

  useEffect(() => {
    let cancelled = false
    fetchHealth()
      .then(() => !cancelled && setBackendOk(true))
      .catch(() => !cancelled && setBackendOk(false))
    return () => {
      cancelled = true
    }
  }, [view])

  return (
    <main className="shell">
      <header className="masthead">
        <button type="button" className="wordmark" onClick={() => setView('home')}>
          ClaimDesk
        </button>
        <span className="masthead-tag">Motor claims, made bearable</span>
      </header>

      {!backendOk ? (
        <p className="backend-banner" role="alert">
          We can't reach our service right now. Please try again in a moment.
        </p>
      ) : null}

      {view === 'home' ? (
        <section className="hero">
          <h1>Filing a claim should be the easy part of a bad day.</h1>
          <p className="hero-lede">
            Tell us what happened in plain words, choose a garage, and follow every step — no phone
            queues, no guessing what we need from you.
          </p>

          <div className="home-choices">
            <button type="button" className="choice" onClick={() => setView('file')}>
              <span className="choice-title">File a claim</span>
              <span className="choice-hint">
                A few short steps. Take them one at a time — we save everything as you go.
              </span>
              <span className="choice-cta">Start →</span>
            </button>
            <button
              type="button"
              className="choice"
              onClick={() => {
                setTrackId('')
                setView('track')
              }}
            >
              <span className="choice-title">Track a claim</span>
              <span className="choice-hint">
                Where things stand, what we need from you, and what happens next.
              </span>
              <span className="choice-cta">Check status →</span>
            </button>
          </div>
        </section>
      ) : null}

      {view === 'file' ? (
        <section className="page">
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setView('home')}>
            ← Home
          </button>
          <FileClaim
            onTracked={(claimId) => {
              setTrackId(claimId)
              setView('track')
            }}
          />
        </section>
      ) : null}

      {view === 'track' ? (
        <section className="page">
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setView('home')}>
            ← Home
          </button>
          <TrackClaim initialId={trackId} />
        </section>
      ) : null}

      <footer className="colophon">
        <span>ClaimDesk · every step of your claim, visible to you</span>
      </footer>
    </main>
  )
}
