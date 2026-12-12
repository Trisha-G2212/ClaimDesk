/**
 * Policy dashboard (Stage 11d): what a customer sees right after their policy
 * verifies — the vehicle and cover they bought, and every claim they've made
 * on this policy, with money figures straight from the backend.
 *
 * No arithmetic beyond display aggregation (sums/counts of fields the server
 * already sent): payouts come from stored engine decisions, the NCB figure is
 * the policy's own ncb_percent × base own-damage premium (same terms the
 * payout engine uses). Nothing is invented for missing data — a field that
 * isn't there simply isn't shown.
 */
import { useEffect, useState } from 'react'
import { fetchClaims } from '../api.js'
import { inr, date, words } from '../format.js'
import { STATUS_GUIDE } from '../status.js'
import Icon from './Icon.jsx'
import Loading from './Loading.jsx'
import ErrorNote from './ErrorNote.jsx'

const TERMINAL = new Set(['SETTLED', 'REJECTED', 'AUTO_CLOSED'])

const TONE_TEXT = {
  neutral: 'tone-neutral',
  amber: 'tone-amber',
  ink: 'tone-ink',
  deep: 'tone-deep',
  good: 'tone-good',
  done: 'tone-done',
  bad: 'tone-bad',
  faded: 'tone-faded',
}

/** One thin arc on a hairline track, a number in the middle. */
function Ring({ share, total, caption, accent }) {
  const R = 40
  const circ = 2 * Math.PI * R
  return (
    <svg viewBox="0 0 100 100" className="pd-ring" role="img" aria-label={`${caption}: ${total}`}>
      <circle cx="50" cy="50" r={R} fill="none" stroke="var(--line)" strokeWidth="8" />
      <circle
        cx="50"
        cy="50"
        r={R}
        fill="none"
        stroke={accent}
        strokeWidth="8"
        strokeLinecap="round"
        strokeDasharray={`${Math.max(share * circ, 0.001)} ${circ}`}
        transform="rotate(-90 50 50)"
        style={{ transition: 'stroke-dasharray 500ms var(--ease)' }}
      />
      <text x="50" y="50" className="ring-num">
        {total}
      </text>
      <text x="50" y="64" className="ring-cap">
        {caption}
      </text>
    </svg>
  )
}

export default function PolicyDashboard({ policy, onTrack, onFile }) {
  const [claims, setClaims] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)
  const [tick, setTick] = useState(0)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    fetchClaims({ policy_number: policy.policy_number, limit: 200, sort: 'created_at', order: 'desc' })
      .then((rows) => {
        if (cancelled) return
        setClaims(rows)
        setError(null)
      })
      .catch((err) => !cancelled && setError(err))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [policy.policy_number, tick])

  const today = new Date().toISOString().slice(0, 10)
  const isActive = policy.end_date >= today
  const ncbStake = Math.round((policy.ncb_percent * policy.base_od_premium_inr) / 100)

  const stats = { total: 0, active: 0, settled: 0, estimated: 0, paid: 0, zeroDep: 0 }
  for (const c of claims || []) {
    stats.total += 1
    if (!TERMINAL.has(c.status)) stats.active += 1
    if (c.status === 'SETTLED') stats.settled += 1
    stats.estimated += c.estimated_payable_inr || 0
    if (c.status === 'SETTLED') {
      stats.paid += ((c.flags || {}).payout_breakdown || {}).estimated_payable_inr || 0
    }
    if (((c.flags || {}).payout_breakdown || {}).zero_dep_applied) stats.zeroDep += 1
  }

  return (
    <section className="pd">
      <header className="pd-hero">
        <div className="pd-hero-main">
          <p className="pd-hero-kicker">Policy {policy.policy_number}</p>
          <h1>
            {policy.make} {policy.model}
          </h1>
          <p className="pd-hero-reg mono">{policy.vehicle_registration}</p>
        </div>
        <div className="pd-hero-side">
          <span className={`pd-valid ${isActive ? 'is-live' : 'is-over'}`}>
            <Icon name={isActive ? 'check' : 'clock'} size={15} />
            {isActive ? `Active till ${date(policy.end_date)}` : `Expired ${date(policy.end_date)}`}
          </span>
          <div className="pd-hero-idv">
            <span className="pd-hero-idv-label">Insured value (IDV)</span>
            <span className="pd-hero-idv-num">{inr(policy.idv_inr)}</span>
            <span className="pd-hero-idv-hint">The maximum we can pay for total loss or theft.</span>
          </div>
        </div>
      </header>

      <div className="pd-strip">
        <div className="pd-stat">
          <span className="pd-stat-num">{stats.active}</span>
          <span className="pd-stat-label">active claims</span>
        </div>
        <div className="pd-stat">
          <span className="pd-stat-num">{stats.settled}</span>
          <span className="pd-stat-label">settled</span>
        </div>
        <div className="pd-stat">
          <span className="pd-stat-num">{inr(stats.estimated)}</span>
          <span className="pd-stat-label">estimated payouts</span>
        </div>
        <div className="pd-stat">
          <span className="pd-stat-num">{inr(stats.paid)}</span>
          <span className="pd-stat-label">paid on settled</span>
        </div>
      </div>

      <div className="pd-cards">
        <div className="pd-card pd-card-ring">
          <Ring
            share={stats.total ? stats.settled / stats.total : 0}
            total={stats.total}
            caption="claims"
            accent="var(--emerald)"
          />
          <div className="pd-ring-copy">
            <span className="pd-card-label">Your claims</span>
            <span className="pd-ring-line">
              <strong>{stats.active}</strong> active
            </span>
            <span className="pd-ring-line">
              <strong>{stats.settled}</strong> settled
            </span>
          </div>
        </div>

        {policy.zero_dep_addon ? (
          <div className="pd-card pd-card-ring">
            <Ring
              share={stats.total ? stats.zeroDep / stats.total : 0}
              total={stats.zeroDep}
              caption="used"
              accent="var(--lime-deep)"
            />
            <div className="pd-ring-copy">
              <span className="pd-card-label">Zero-dep usage</span>
              <span className="pd-ring-line">
                Applied on <strong>{stats.zeroDep}</strong> of {stats.total} claim
                {stats.total === 1 ? '' : 's'}
              </span>
              <span className="pd-ring-line pd-ring-dim">
                No depreciation cut on parts — we pay more of the bill.
              </span>
            </div>
          </div>
        ) : (
          <div className="pd-card">
            <span className="pd-card-label">Zero-dep cover</span>
            <span className="pd-card-value">Not added</span>
            <span className="pd-card-hint">
              Replaced parts are paid after depreciation, per our standard terms.
            </span>
          </div>
        )}

        <div className="pd-card">
          <span className="pd-card-label">No-claim bonus</span>
          <span className="pd-card-value pd-card-ncb">
            {policy.ncb_percent > 0 ? `${policy.ncb_percent}%` : 'None yet'}
          </span>
          <span className="pd-card-hint">
            {policy.ncb_percent > 0
              ? `${inr(ncbStake)} of your premium is this discount — it's at stake when you claim.`
              : 'Earned claim-free year by year, starting at renewal.'}
          </span>
        </div>

        <div className="pd-card pd-card-actions">
          <span className="pd-card-label">Next step</span>
          <button type="button" className="btn btn-primary" onClick={onFile}>
            <Icon name="file" size={16} /> File a new claim
          </button>
          <span className="pd-card-hint">
            {isActive
              ? 'Two minutes, guided, saved as you go.'
              : 'This policy has expired — new incidents may not be payable.'}
          </span>
        </div>
      </div>

      <section className="status-section">
        <h3>Claim history on this policy</h3>
        {loading ? <Loading label="Fetching your claims…" /> : null}
        {error ? <ErrorNote message={error.message} onRetry={() => setTick((n) => n + 1)} /> : null}
        {!loading && !error && claims && claims.length === 0 ? (
          <div className="empty">
            <p className="empty-title">No claims yet</p>
            <p className="empty-hint">Nothing filed on this policy so far — long may it last.</p>
          </div>
        ) : null}
        {!loading && claims && claims.length > 0 ? (
          <ul className="pd-claims">
            {claims.map((claim) => {
              const guide = STATUS_GUIDE[claim.status] || { label: words(claim.status), tone: 'neutral' }
              const docsNeeded = claim.status === 'DOCS_PENDING'
              return (
                <li key={claim.claim_id}>
                  <button type="button" onClick={() => onTrack(claim.claim_id)}>
                    {docsNeeded ? <span className="pd-claim-flag" aria-hidden="true" /> : null}
                    <span className="pd-claim-main">
                      <span className="pd-claim-id mono">{claim.claim_id}</span>
                      <span className="pd-claim-meta">
                        {words(claim.claim_type)} · incident {date(claim.incident_date)}
                      </span>
                    </span>
                    <span className="pd-claim-side">
                      {claim.estimated_payable_inr != null ? (
                        <span className="pd-claim-amount">{inr(claim.estimated_payable_inr)}</span>
                      ) : null}
                      <span className={`status ${TONE_TEXT[guide.tone] || ''} status-faded`}>
                        <span className="status-dot" aria-hidden="true" />
                        {guide.label}
                      </span>
                    </span>
                    <Icon name="arrow" size={16} />
                  </button>
                </li>
              )
            })}
          </ul>
        ) : null}
      </section>
    </section>
  )
}
