import { useEffect, useState } from 'react'
import { fetchHealth } from './api.js'
import FileClaim from './components/FileClaim.jsx'
import TrackClaim from './components/TrackClaim.jsx'
import PolicyDashboard from './components/PolicyDashboard.jsx'
import AiAssistant from './components/AiAssistant.jsx'
import Landing from './components/Landing.jsx'
import Icon from './components/Icon.jsx'
import './App.css'

export default function App() {
  const [view, setView] = useState('home') // home | file | track | policy | ai
  const [trackId, setTrackId] = useState('')
  const [trackMode, setTrackMode] = useState('claim') // claim | history
  const [policyData, setPolicyData] = useState(null)
  const [prefill, setPrefill] = useState('')
  const [prefillType, setPrefillType] = useState('')
  const [aiPreset, setAiPreset] = useState('')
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
        <Landing
          onVerified={(policy) => {
            setPolicyData(policy)
            setView('policy')
          }}
          onFile={(policyNumber) => {
            setPrefill(policyNumber)
            setView('file')
          }}
          onOpenWizard={(claimType) => {
            setPrefill('')
            setPrefillType(claimType || '')
            setView('file')
          }}
          onTrackPolicy={(policyNumber) => {
            setTrackMode('claim')
            setTrackId(policyNumber)
            setView('track')
          }}
          onHistory={(policyNumber) => {
            setTrackMode('history')
            setTrackId(policyNumber)
            setView('track')
          }}
          onOpenAi={(type) => {
            setAiPreset(typeof type === 'string' ? type : '')
            setView('ai')
          }}
        />
      ) : null}

      {view === 'ai' ? (
        <section className="page">
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setView('home')}>
            ← Home
          </button>
          <AiAssistant
            key={aiPreset}
            presetType={aiPreset}
            onTracked={(claimId) => {
              setTrackId(claimId)
              setView('track')
            }}
          />
        </section>
      ) : null}

      {view === 'file' ? (
        <section className="page">
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setView('home')}>
            ← Home
          </button>
          <FileClaim
            initialPolicy={prefill}
            initialType={prefillType}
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
          <TrackClaim initialId={trackId} historyMode={trackMode === 'history'} />
        </section>
      ) : null}

      <footer className="colophon">
        <span>ClaimDesk · every step of your claim, visible to you</span>
      </footer>
    </main>
  )
}
