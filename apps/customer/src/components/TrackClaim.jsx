import { useEffect, useState } from 'react'
import { fetchClaim, fetchClaims, submitNcbDecision } from '../api.js'
import { date, datetime, inr, words } from '../format.js'
import { STATUS_GUIDE, DOC_LABELS } from '../status.js'
import EmptyState from './EmptyState.jsx'
import Loading from './Loading.jsx'
import ErrorNote from './ErrorNote.jsx'

/**
 * Claim tracking (§3.1): current status in plain words, what we need from the
 * customer, what happens next — all read from the persisted claim record.
 */
export default function TrackClaim({ initialId = '', historyMode = false }) {
  const [query, setQuery] = useState(initialId)
  const [claim, setClaim] = useState(null)
  const [matches, setMatches] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  async function search(event) {
    event?.preventDefault()
    const q = query.trim()
    if (!q) return
    setLoading(true)
    setError(null)
    setMatches(null)
    setClaim(null)
    try {
      if (/^cl-\d+$/i.test(q)) {
        setClaim(await fetchClaim(q.toUpperCase()))
      } else {
        const rows = await fetchClaims({ q, limit: 20 })
        if (historyMode) {
          // History view: the whole list is the point, even a single claim.
          setMatches(rows)
          if (rows.length === 0)
            setError(`No claims filed on "${q}" yet. Check the policy number on your documents.`)
        } else if (rows.length === 1) setClaim(rows[0].claim_id ? await fetchClaim(rows[0].claim_id) : null)
        else if (rows.length === 0)
          setError(`No claim found for "${q}". Check the claim ID (it looks like CL-0101) or the policy number on your documents.`)
        else setMatches(rows)
      }
    } catch (err) {
      setError(err.status === 404 ? `No claim found with ID ${q}. Double-check the letters and digits.` : err.message)
    } finally {
      setLoading(false)
    }
  }

  // Arriving from the confirmation screen: run the search immediately so the
  // customer never lands on an empty state with their ID already typed.
  useEffect(() => {
    if (initialId) search()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialId])

  return (
    <div className="track">
      {historyMode ? (
        <header className="track-head">
          <h2>Claim history</h2>
          <p className="step-hint">Everything filed on policy {query.trim().toUpperCase()}.</p>
        </header>
      ) : (
        <form onSubmit={search} className="track-search">
          <input
            className="control control-grow"
            placeholder="Your claim ID (CL-…) or policy number…"
            aria-label="Claim ID or policy number"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button type="submit" className="btn btn-primary" disabled={!query.trim() || loading}>
            {loading ? 'Looking…' : 'Find my claim'}
          </button>
        </form>
      )}

      {loading ? <Loading label="Finding your claim…" /> : null}
      {error && !loading ? <ErrorNote message={error} /> : null}

      {matches ? (
        <div className="match-list">
          <p className="step-hint">
            {historyMode
              ? `${matches.length} claim${matches.length === 1 ? '' : 's'} on this policy — open one:`
              : `We found ${matches.length} claims for that policy — pick yours:`}
          </p>
          {matches.map((row) => (
            <button
              key={row.claim_id}
              type="button"
              className="match-row"
              onClick={async () => {
                setMatches(null)
                setLoading(true)
                try {
                  setClaim(await fetchClaim(row.claim_id))
                } catch (err) {
                  setError(err.message)
                } finally {
                  setLoading(false)
                }
              }}
            >
              <span className="mono">{row.claim_id}</span>
              <span className="cap">{row.claim_type}</span>
              <span className="muted">{date(row.incident_date)}</span>
              <span className="muted">{STATUS_GUIDE[row.status]?.label || words(row.status)}</span>
            </button>
          ))}
        </div>
      ) : null}

      {claim ? <ClaimStatus claim={claim} onRefresh={(c) => setClaim(c)} /> : null}

      {!claim && !matches && !loading && !error ? (
        <EmptyState
          title="Your claim, explained as it moves."
          hint="Enter the claim ID from your confirmation, or your policy number."
        />
      ) : null}
    </div>
  )
}

function ClaimStatus({ claim, onRefresh }) {
  const guide = STATUS_GUIDE[claim.status] || {
    label: words(claim.status),
    tone: 'neutral',
    doing: 'Your claim is being handled.',
    needed: 'Nothing from you right now.',
    next: "We'll keep you updated here.",
  }
  const missingDocs = (claim.documents || []).filter((d) => !d.provided)
  const grossTotal = (claim.estimate_lines || []).reduce((s, l) => s + l.amount_inr, 0)
  const breakdown = claim.flags?.payout_breakdown || null

  return (
    <article className="claim-status">
      <header className="status-head">
        <div>
          <p className="review-kicker mono">{claim.claim_id} · {claim.claim_type} · {date(claim.incident_date)}</p>
          <h2 className={`status-big tone-${guide.tone}`}>{guide.label}</h2>
        </div>
      </header>

      <div className="guide-grid">
        <div className="guide-cell">
          <p className="guide-title">What's happening</p>
          <p>{guide.doing}</p>
        </div>
        <div className={`guide-cell${guide.needed !== 'Nothing from you right now.' ? ' guide-attention' : ''}`}>
          <p className="guide-title">What we need from you</p>
          <p>{guide.needed}</p>
        </div>
        <div className="guide-cell">
          <p className="guide-title">What happens next</p>
          <p>{guide.next}</p>
        </div>
      </div>

      {missingDocs.length > 0 ? (
        <div className="needed-box" role="note">
          <p className="needed-title">Documents we're waiting for</p>
          <ul>
            {missingDocs.map((d) => (
              <li key={d.doc_type}>{DOC_LABELS[d.doc_type] || words(d.doc_type)}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {claim.status === 'DOCS_PENDING' && missingDocs.length === 0 ? (
        <p className="reassure">You're all caught up on documents — review starts shortly.</p>
      ) : null}

      {missingDocs.length > 0 ? (
        <p className="step-hint">
          Share these with your garage or surveyor — we'll confirm the moment they're in.
        </p>
      ) : null}

      {claim.status === 'CUSTOMER_CONFIRMATION_PENDING' && claim.flags?.ncb_at_stake_inr != null ? (
        <NcbDecisionCard
          claim={claim}
          onDecided={(updated) => onRefresh?.(updated)}
        />
      ) : null}

      {/* A payout number is only meaningful once there is something to
          price: without estimate lines (assessment still at the garage) the
          engine's ₹0 is a floor, not an offer — show the awaiting state
          instead. Theft is priced from the IDV, so its card always shows. */}
      {breakdown && (claim.estimate_lines?.length > 0 || claim.claim_type === 'theft') ? (
        <PayoutCard breakdown={breakdown} />
      ) : null}

      {claim.estimate_lines?.length > 0 ? (
        <section className="status-section">
          <h3>Repair estimate</h3>
          <table className="lines">
            <tbody>
              {claim.estimate_lines.map((line, i) => (
                <tr key={`${line.part}-${i}`}>
                  <td>{line.part}</td>
                  <td className="muted">{words(line.part_type)}</td>
                  <td className="num mono">{inr(line.amount_inr)}</td>
                </tr>
              ))}
              <tr className="total-row">
                <td colSpan={2}>Total (before depreciation)</td>
                <td className="num mono">{inr(grossTotal)}</td>
              </tr>
            </tbody>
          </table>
          {claim.estimated_payable_inr != null && !breakdown ? (
            <p className="reassure">Recorded payable on your claim: {inr(claim.estimated_payable_inr)}</p>
          ) : null}
          {claim.estimated_payable_inr == null ? (
            <p className="step-hint">
              The final payable amount is worked out by our team using your policy's terms — you'll
              see it here once review completes.
            </p>
          ) : null}
        </section>
      ) : claim.claim_type !== 'theft' ? (
        /* No estimate yet is NOT ₹0 — say plainly what is happening instead
           of showing an empty number (assessment is a garage + ops job). */
        <section className="status-section">
          <h3>Repair estimate</h3>
          <div className="awaiting-box">
            <p className="awaiting-title">Awaiting garage assessment</p>
            <p>
              Your claim is with <strong>{claim.garage?.name || 'the network garage'}</strong>. Once their
              itemised quote is in, our team works out the exact payout from your policy terms — it
              appears here the moment it's ready. No action needed from you.
            </p>
          </div>
        </section>
      ) : (
        <section className="status-section">
          <h3>Payout</h3>
          <p className="reassure">
            Theft claims are settled against your policy's insured value minus the deductible — no
            repair estimate is needed.
          </p>
        </section>
      )}

      <section className="status-section">
        <h3>Your claim's journey so far</h3>
        <ol className="timeline">
          {[...(claim.events || [])]
            .reverse()
            // SLA breach alerts go to our ops lead only — not part of the
            // customer's story, so they never appear on this timeline.
            .filter((event) => event.kind !== 'SLA_BREACH')
            .map((event, i) => (
              <li key={`${event.created_at}-${i}`} className="timeline-item">
                <p className="timeline-meta">
                  <span className="mono">{datetime(event.created_at)}</span>
                  {event.actor === 'SYSTEM' ? <span className="auto-chip">Automated</span> : null}
                  <span className="timeline-kind">{friendlyEvent(event)}</span>
                </p>
                {/* Note bodies stay in the ops audit trail — the customer sees that
                    the team acted, not what was written internally. */}
              </li>
            ))}
        </ol>
      </section>
    </article>
  )
}

/** The R6 decision, in the customer's hands: compare the payout with the
 *  no-claim bonus it would cost, then choose. Nothing is decided silently. */
function NcbDecisionCard({ claim, onDecided }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const payout = claim.estimated_payable_inr ?? 0
  const atStake = claim.flags.ncb_at_stake_inr

  async function decide(decision) {
    setBusy(true)
    setError(null)
    try {
      onDecided(await submitNcbDecision(claim.claim_id, decision))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="ncb-card" aria-label="No-claim bonus decision">
      <h3>Your decision</h3>
      <p>
        This claim pays <strong>{inr(payout)}</strong>. If we pay it, your no-claim bonus at the
        next renewal drops — that's worth <strong>{inr(atStake)}</strong>.
      </p>
      <p className="ncb-question">Would you like to go ahead with this claim?</p>
      <div className="ncb-actions">
        <button
          type="button"
          className="btn btn-primary"
          disabled={busy}
          onClick={() => decide('PROCEED')}
        >
          Yes, continue my claim
        </button>
        <button
          type="button"
          className="btn btn-secondary"
          disabled={busy}
          onClick={() => decide('WITHDRAW')}
        >
          No, withdraw it
        </button>
      </div>
      <p className="step-hint">
        Withdrawing keeps your no-claim bonus — the claim simply closes.
      </p>
      {error ? <p className="action-error" role="alert">{error}</p> : null}
    </section>
  )
}

/** The estimate, in the customer's terms: what the repair costs, what the
 *  policy deducts, what we pay. Values come from the backend's calculation. */
function PayoutCard({ breakdown }) {
  const money = (v) =>
    Number.isInteger(v)
      ? inr(v)
      : `₹${v.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
  return (
    <section className="status-section" aria-label="Estimated payout">
      <h3>Estimated payout</h3>
      {breakdown.theft ? (
        <p className="payout-lead">
          Your car's insured value ({inr(breakdown.idv_cap_inr)}) minus the compulsory deductible.
        </p>
      ) : (
        <table className="lines payout-rows">
          <tbody>
            {breakdown.lines.map((line, i) => (
              <tr key={`${line.part}-${i}`}>
                <td>{line.part}</td>
                <td className="num mono">
                  {money(line.payable_inr)}
                  {line.depreciation_percent > 0 ? (
                    <span className="payout-dep"> ({line.depreciation_percent}% depreciation)</span>
                  ) : null}
                </td>
              </tr>
            ))}
            <tr className="muted">
              <td>Compulsory deductible</td>
              <td className="num mono">−{inr(breakdown.deductible_inr)}</td>
            </tr>
            {breakdown.capped ? (
              <tr className="muted">
                <td>Policy maximum (IDV) applied</td>
                <td className="num mono">{inr(breakdown.idv_cap_inr)}</td>
              </tr>
            ) : null}
            {breakdown.floored ? (
              <tr className="muted">
                <td>Minimum of ₹0 applied</td>
                <td className="num mono">₹0</td>
              </tr>
            ) : null}
          </tbody>
          <tfoot>
            <tr className="total-row">
              <td>We estimate we'll pay</td>
              <td className="num mono">{inr(breakdown.estimated_payable_inr)}</td>
            </tr>
          </tfoot>
        </table>
      )}
      {breakdown.zero_dep_applied ? (
        <p className="reassure">Your zero-depreciation add-on covered the parts' wear — no depreciation was deducted.</p>
      ) : null}
      <p className="step-hint">
        This is an estimate based on your policy's terms. The final amount is confirmed by our
        team during review.
      </p>
    </section>
  )
}

function friendlyEvent(event) {
  if (event.kind === 'FILED') return 'Claim filed'
  if (event.kind === 'NOTE') return 'Update from our team'
  if (event.kind === 'REMINDER_SENT') return 'We sent you a reminder about the pending documents'
  if (event.kind === 'STATUS_CHANGED') {
    const from = STATUS_GUIDE[event.from_status]?.label || words(event.from_status)
    const to = STATUS_GUIDE[event.to_status]?.label || words(event.to_status)
    return `${from} → ${to}`
  }
  return words(event.kind)
}
