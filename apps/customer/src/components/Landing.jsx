/**
 * Landing (Stage 11d): icon navigation around a single gate.
 *
 * The four circles are the whole product map — File, Track, My policy,
 * History. Filing needs nothing (wizard step 1 verifies anyway); the other
 * three need a policy, so they set an "intent" and the gate carries it:
 * policy number → registration check → straight to the promised destination.
 * Verification is demanded exactly when needed, never sooner (DECISION_LOG
 * #12, #29): a policy number alone never reveals claim data.
 *
 * Every number shown is fetched live and fails silent — the garage count and
 * the "N claims filed so far" hint disappear rather than get invented.
 */
import { useEffect, useState } from 'react'
import { fetchClaims, fetchGarages, verifyPolicy } from '../api.js'
import Icon from './Icon.jsx'
import ErrorNote from './ErrorNote.jsx'


// The four claim types the engine knows (B1), each with its glyph.
const TYPE_BUBBLES = [
  { value: 'accident', icon: 'car', label: 'Accident' },
  { value: 'theft', icon: 'key', label: 'Theft' },
  { value: 'flood', icon: 'drop', label: 'Flood' },
  { value: 'glass', icon: 'glass', label: 'Glass' },
]

// Icon navigation: the five things a customer ever comes to do.
const NAV = [
  { intent: 'ai', icon: 'star', label: 'File with AI', hint: 'Describe it, we type it' },
  { intent: 'file', icon: 'file', label: 'File claim', hint: 'Start a new claim' },
  { intent: 'track', icon: 'search', label: 'Track claim', hint: 'Follow an existing one' },
  { intent: 'policy', icon: 'shield', label: 'My policy', hint: 'Cover, IDV, NCB' },
  { intent: 'history', icon: 'clock', label: 'History', hint: 'Every claim filed' },
]

// A preview of the tracking timeline — the same statuses the backend emits,
// in customer words. Ornament only: not clickable, shows no data.
const JOURNEY = [
  { icon: 'check', label: 'Claim received' },
  { icon: 'file', label: 'Documents checked' },
  { icon: 'search', label: 'Under review' },
  { icon: 'bolt', label: 'Approved' },
  { icon: 'shield', label: 'Settled' },
]

const INTENT_LINE = {
  track: 'Enter your policy number and we will pull up your claim.',
  policy: 'Enter your policy number to open your cover.',
  history: 'Enter your policy number to see everything filed on it.',
}

export default function Landing({ onVerified, onFile, onOpenWizard, onTrackPolicy, onHistory, onOpenAi }) {
  const [stage, setStage] = useState('ask') // ask | choose | verify
  const [intent, setIntent] = useState(null) // track | policy | history
  const [policyNumber, setPolicyNumber] = useState('')
  const [registration, setRegistration] = useState('')
  const [claimCount, setClaimCount] = useState(null)
  const [networkGarages, setNetworkGarages] = useState(null)
  const [verifying, setVerifying] = useState(false)
  const [error, setError] = useState(null)

  const pid = policyNumber.trim().toUpperCase()
  const ready = pid.length >= 4

  // One quiet fact line, from real data; a failure just hides the number.
  useEffect(() => {
    let cancelled = false
    fetchGarages()
      .then((garages) => {
        if (!cancelled) setNetworkGarages(garages.filter((g) => g.network).length)
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [])

  function navigate(item) {
    setError(null)
    if (item.intent === 'file') {
      onFile('')
      return
    }
    if (item.intent === 'ai') {
      onOpenAi()
      return
    }
    setIntent(item.intent)
    if (ready) {
      setStage('verify')
      fetchClaims({ policy_number: pid, limit: 200, sort: 'created_at', order: 'desc' })
        .then((rows) => setClaimCount(rows.length))
        .catch(() => setClaimCount(null))
    } else {
      setStage('ask')
    }
  }

  function proceed(event) {
    event.preventDefault()
    if (!ready) return
    setError(null)
    if (intent) {
      setStage('verify')
    } else {
      setStage('choose')
    }
    fetchClaims({ policy_number: pid, limit: 200, sort: 'created_at', order: 'desc' })
      .then((rows) => setClaimCount(rows.length))
      .catch(() => setClaimCount(null))
  }

  async function confirmRegistration(event) {
    event.preventDefault()
    if (!registration.trim()) return
    setVerifying(true)
    setError(null)
    try {
      const policy = await verifyPolicy(pid, registration.trim().toUpperCase())
      if (intent === 'track') onTrackPolicy(pid)
      else if (intent === 'history') onHistory(pid)
      else onVerified(policy)
    } catch (err) {
      setError(err)
      setVerifying(false)
    }
  }

  function backToAsk() {
    setStage('ask')
    setIntent(null)
    setError(null)
  }

  return (
    <section className="landing">
      <Icon name="car" size={360} className="landing-ghost" />

      <div className="landing-grid">
        <div className="landing-copy">
          <p className="landing-kicker">ClaimDesk motor insurance</p>
          <h1>
            Claims, minus the <em>headache</em>.
          </h1>
          <p className="landing-lede">
            One policy number and we take it from there — file in about two minutes, or follow
            your claim as it moves.
          </p>

          <button type="button" className="ai-hero-cta" onClick={onOpenAi}>
            <Icon name="star" size={18} />
            <span className="ai-hero-cta-copy">
              <strong>File a claim with AI</strong>
              <span>Describe it in your own words — we fill in the form</span>
            </span>
            <Icon name="arrow" size={17} />
          </button>

          <nav className="landing-nav" aria-label="What do you want to do?">
            {NAV.map((item) => (
              <button
                key={item.intent}
                type="button"
                className={`nav-bubble${intent === item.intent && stage === 'ask' ? ' is-picked' : ''}`}
                onClick={() => navigate(item)}
              >
                <span className="bubble">
                  <Icon name={item.icon} size={22} />
                </span>
                <span className="bubble-label">{item.label}</span>
              </button>
            ))}
          </nav>

          <div className="landing-card" key={stage}>
            {stage === 'ask' ? (
              <form className="landing-gate" onSubmit={proceed}>
                {intent ? <p className="landing-hint">{INTENT_LINE[intent]}</p> : null}
                <div className="landing-gate-row">
                  <input
                    className="landing-input"
                    placeholder={intent ? 'Your policy number' : 'Policy number, e.g. MP-1002'}
                    aria-label="Policy number"
                    autoFocus={Boolean(intent)}
                    autoComplete="off"
                    spellCheck="false"
                    value={policyNumber}
                    onChange={(e) => setPolicyNumber(e.target.value)}
                  />
                  <button type="submit" className="btn btn-primary landing-go" disabled={!ready}>
                    Continue <Icon name="arrow" size={17} />
                  </button>
                </div>
              </form>
            ) : null}

            {stage === 'choose' ? (
              <div className="landing-tiles">
                <button type="button" className="landing-tile" onClick={() => onFile(pid)}>
                  <span className="landing-tile-icon" aria-hidden="true">
                    <Icon name="file" size={20} />
                  </span>
                  <span className="landing-tile-copy">
                    <span className="landing-tile-title">File a new claim</span>
                    <span className="landing-tile-sub">Two minutes, start to finish.</span>
                  </span>
                  <Icon name="arrow" size={17} />
                </button>

                <button type="button" className="landing-tile" onClick={() => setStage('verify')}>
                  <span className="landing-tile-icon" aria-hidden="true">
                    <Icon name="search" size={20} />
                  </span>
                  <span className="landing-tile-copy">
                    <span className="landing-tile-title">Track this policy</span>
                    <span className="landing-tile-sub">
                      {claimCount
                        ? `${claimCount} claim${claimCount === 1 ? '' : 's'} filed so far.`
                        : 'Status, documents and payouts.'}
                    </span>
                  </span>
                  <Icon name="arrow" size={17} />
                </button>

                <button type="button" className="landing-back" onClick={backToAsk}>
                  ← Use a different policy number
                </button>
              </div>
            ) : null}

            {stage === 'verify' ? (
              <form className="landing-verify" onSubmit={confirmRegistration}>
                <p className="landing-verify-lede">
                  {intent === 'history'
                    ? 'Almost there — confirm the registration and we will list every claim on '
                    : "Almost there — confirm the registration on policy "}
                  <strong className="mono">{pid}</strong>.
                </p>
                <div className="landing-gate-row">
                  <input
                    className="landing-input"
                    placeholder="Vehicle registration, e.g. PB10CD5678"
                    aria-label="Vehicle registration"
                    autoComplete="off"
                    spellCheck="false"
                    value={registration}
                    onChange={(e) => setRegistration(e.target.value)}
                  />
                  <button
                    type="submit"
                    className="btn btn-primary landing-go"
                    disabled={!registration.trim() || verifying}
                  >
                    {verifying ? 'Checking…' : 'Open'}
                  </button>
                </div>
                {error ? <ErrorNote message={error.message} /> : null}
                <button type="button" className="landing-back" onClick={backToAsk}>
                  ← Back
                </button>
              </form>
            ) : null}
          </div>

          <div className="type-row" role="group" aria-label="Start a claim by type">
            <span className="type-row-label">Straight to it —</span>
            {TYPE_BUBBLES.map((bubble) => (
              <button
                key={bubble.value}
                type="button"
                className="type-bubble"
                title={`File a ${bubble.label.toLowerCase()} claim`}
                onClick={() => onOpenWizard(bubble.value)}
              >
                <span className="bubble">
                  <Icon name={bubble.icon} size={24} />
                </span>
                <span className="bubble-label">{bubble.label}</span>
              </button>
            ))}
          </div>

          <ul className="landing-facts">
            <li>
              <Icon name="clock" size={16} /> Files in about two minutes
            </li>
            <li>
              <Icon name="check" size={16} />{' '}
              {networkGarages
                ? `Cashless at ${networkGarages} network garages`
                : 'Cashless at network garages'}
            </li>
            <li>
              <Icon name="shield" size={16} /> Every status in plain words
            </li>
          </ul>
        </div>

        <div className="landing-art" aria-hidden="true">
          <span className="ring ring-1" />
          <span className="ring ring-2" />
          <Icon name="star" size={26} className="sparkle sparkle-a" />
          <Icon name="star" size={15} className="sparkle sparkle-b" />

          <div className="journey">
            <p className="journey-title">Every step, visible</p>
            <ol>
              {JOURNEY.map((step, index) => (
                <li key={step.label} className={index === 0 ? 'is-now' : ''}>
                  <span className="j-dot">
                    <Icon name={step.icon} size={14} />
                  </span>
                  <span>{step.label}</span>
                </li>
              ))}
            </ol>
            <p className="journey-caption">no black boxes, ever</p>
          </div>

          <div className="journey-chip">
            <Icon name="bolt" size={15} /> Small eligible claims fast-track automatically
          </div>
        </div>
      </div>
    </section>
  )
}
