import { useEffect, useState } from 'react'
import { fetchHealth } from './api.js'
import FileClaim from './components/FileClaim.jsx'
import TrackClaim from './components/TrackClaim.jsx'
import PolicyDashboard from './components/PolicyDashboard.jsx'
import Icon from './components/Icon.jsx'
import './App.css'

export default function App() {
  const [view, setView] = useState('home') // home | file | track | policy
  const [trackId, setTrackId] = useState('')
  const [policyData, setPolicyData] = useState(null)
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
          <div className="hero-emblem" aria-hidden="true">
            <Icon name="shield" size={30} />
          </div>
          <p className="hero-kicker">ClaimDesk motor insurance</p>
          <h1>
            Filing a claim should be the <em>easy</em> part of a bad day.
          </h1>
          <p className="hero-lede">
            Tell us what happened in plain words, choose a garage, and follow every step — no phone
            queues, no guessing what we need from you.
          </p>

          <div className="home-choices">
            <button type="button" className="choice" onClick={() => setView('file')}>
              <span className="choice-icon" aria-hidden="true">
                <Icon name="file" size={22} />
              </span>
              <span className="choice-copy">
                <span className="choice-title">File a claim</span>
                <span className="choice-hint">
                  A few short steps. Take them one at a time — we save everything as you go.
                </span>
                <span className="choice-cta">
                  Start <Icon name="arrow" size={16} />
                </span>
              </span>
            </button>
            <button
              type="button"
              className="choice"
              onClick={() => {
                setTrackId('')
                setView('track')
              }}
            >
              <span className="choice-icon" aria-hidden="true">
                <Icon name="search" size={22} />
              </span>
              <span className="choice-copy">
                <span className="choice-title">Track a claim</span>
                <span className="choice-hint">
                  Where things stand, what we need from you, and what happens next.
                </span>
                <span className="choice-cta">
                  Check status <Icon name="arrow" size={16} />
                </span>
              </span>
            </button>
          </div>

          <ul className="hero-points">
            <li>
              <Icon name="clock" size={17} /> Files in about two minutes
            </li>
            <li>
              <Icon name="check" size={17} /> Every status explained in plain words
            </li>
            <li>
              <Icon name="car" size={17} /> Cashless at 4 network garages
            </li>
          </ul>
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
            onPolicyDashboard={(policy) => {
              setPolicyData(policy)
              setView('policy')
            }}
          />
        </section>
      ) : null}

      {view === 'policy' && policyData ? (
        <section className="page">
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setView('home')}>
            ← Home
          </button>
          <PolicyDashboard
            policy={policyData}
            onTrack={(claimId) => {
              setTrackId(claimId)
              setView('track')
            }}
            onFile={() => setView('file')}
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
