/**
 * Landing (Stage 11c): a bold, quiet hero built around one interaction.
 *
 * Left column: one statement headline, the policy-number gate card, quick
 * claim-type circles (they open the wizard with that incident type already
 * chosen) and only verifiable facts — the cashless-garage count is fetched
 * live from the garages API and fails silent.
 * Right column: pure ornament with meaning — the claim journey preview,
 * drawn from the real status vocabulary, so the art teaches the product.
 * No stock illustrations, no fabricated numbers anywhere.
 *
 * The gate itself is unchanged from S11b: policy number first; tracking
 * demands the vehicle registration inline before any claim data shows
 * (DECISION_LOG #12, #29); filing defers verification to wizard step 1.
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

// A preview of the tracking timeline — the same statuses the backend emits,
// in customer words. Ornament only: not clickable, shows no data.
const JOURNEY = [
  { icon: 'check', label: 'Claim received' },
  { icon: 'file', label: 'Documents checked' },
  { icon: 'search', label: 'Under review' },
  { icon: 'bolt', label: 'Approved' },
  { icon: 'shield', label: 'Settled' },
]

export default function Landing({ onVerified, onFile, onOpenWizard }) {
  const [stage, setStage] = useState('ask') // ask | choose | verify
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

  function proceed(event) {
    event.preventDefault()
    if (!ready) return
    setError(null)
    setStage('choose')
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
      onVerified(policy)
    } catch (err) {
      setError(err)
      setVerifying(false)
    }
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

          <div className="landing-card" key={stage}>
            {stage === 'ask' ? (
              <form className="landing-gate" onSubmit={proceed}>
                <input
                  className="landing-input"
                  placeholder="Policy number, e.g. MP-1002"
                  aria-label="Policy number"
                  autoComplete="off"
                  spellCheck="false"
                  value={policyNumber}
                  onChange={(e) => setPolicyNumber(e.target.value)}
                />
                <button type="submit" className="btn btn-primary landing-go" disabled={!ready}>
                  Continue <Icon name="arrow" size={17} />
                </button>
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

                <button type="button" className="landing-back" onClick={() => setStage('ask')}>
                  ← Use a different policy number
                </button>
              </div>
            ) : null}

            {stage === 'verify' ? (
              <form className="landing-verify" onSubmit={confirmRegistration}>
                <p className="landing-verify-lede">
                  Almost there — confirm the registration on policy{' '}
                  <strong className="mono">{pid}</strong> and we'll open your claims.
                </p>
                <div className="landing-gate">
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
                    {verifying ? 'Checking…' : 'Show my claims'}
                  </button>
                </div>
                {error ? <ErrorNote message={error.message} /> : null}
                <button
                  type="button"
                  className="landing-back"
                  onClick={() => {
                    setStage('choose')
                    setError(null)
                  }}
                >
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
        </div>
      </div>
    </section>
  )
}
