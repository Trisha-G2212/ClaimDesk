/**
 * Landing (Stage 11 redesign): the whole front page is one field.
 *
 * The customer types a policy number; the card then offers the only two
 * things they came for — file a new claim, or see this policy's claims.
 * Verification is demanded exactly when it is needed, never sooner:
 *  - Track shows data, so it asks for the vehicle registration inline
 *    (the same policy+registration contract as POST /api/policies/verify,
 *    DECISION_LOG #12 — a policy number alone never reveals claims);
 *  - File needs no lookup here: wizard step 1 verifies policy+registration
 *    anyway, so we just carry the number over, prefilled.
 * The claim count shown under Track comes from the real claims API; if the
 * lookup fails or the policy is unknown it stays silent instead of guessing.
 */
import { useState } from 'react'
import { fetchClaims, verifyPolicy } from '../api.js'
import Icon from './Icon.jsx'
import ErrorNote from './ErrorNote.jsx'

export default function Landing({ onVerified, onFile, onOpenWizard }) {
  const [stage, setStage] = useState('ask') // ask | choose | verify
  const [policyNumber, setPolicyNumber] = useState('')
  const [registration, setRegistration] = useState('')
  const [claimCount, setClaimCount] = useState(null)
  const [verifying, setVerifying] = useState(false)
  const [error, setError] = useState(null)

  const pid = policyNumber.trim().toUpperCase()
  const ready = pid.length >= 4

  function proceed(event) {
    event.preventDefault()
    if (!ready) return
    setError(null)
    setStage('choose')
    // Real context for the choice: how many claims already exist. Decorative
    // only — a failure or a zero never blocks either path.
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
      <Icon name="car" size={340} className="landing-ghost" />

      <div className="landing-inner">
        <h1>
          One field, and we take it from here. Start with your{' '}
          <em>policy number</em>.
        </h1>

        <div className="landing-card" key={stage}>
          {stage === 'ask' ? (
            <form className="landing-gate" onSubmit={proceed}>
              <input
                className="landing-input"
                placeholder="MP-1002"
                aria-label="Policy number"
                autoComplete="off"
                spellCheck="false"
                value={policyNumber}
                onChange={(e) => setPolicyNumber(e.target.value)}
              />
              <button type="submit" className="btn btn-primary landing-go" disabled={!ready}>
                Continue <Icon name="arrow" size={16} />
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
                Almost there — confirm the registration on policy <strong className="mono">{pid}</strong>{' '}
                and we'll open your claims.
              </p>
              <div className="landing-gate">
                <input
                  className="landing-input"
                  placeholder="PB10CD5678"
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

        <p className="landing-alt">
          Policy number not handy?{' '}
          <button type="button" className="landing-alt-link" onClick={() => onOpenWizard()}>
            File a claim the long way →
          </button>
        </p>
      </div>
    </section>
  )
}
