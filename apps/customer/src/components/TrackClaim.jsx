import { useEffect, useState } from 'react'
import { fetchClaim, fetchClaims } from '../api.js'
import { date, datetime, inr, words } from '../format.js'
import { STATUS_GUIDE, DOC_LABELS } from '../status.js'
import EmptyState from './EmptyState.jsx'
import Loading from './Loading.jsx'
import ErrorNote from './ErrorNote.jsx'

/**
 * Claim tracking (§3.1): current status in plain words, what we need from the
 * customer, what happens next — all read from the persisted claim record.
 */
export default function TrackClaim({ initialId = '' }) {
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
        if (rows.length === 1) setClaim(rows[0].claim_id ? await fetchClaim(rows[0].claim_id) : null)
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

      {loading ? <Loading label="Finding your claim…" /> : null}
      {error && !loading ? <ErrorNote message={error} /> : null}

      {matches ? (
        <div className="match-list">
          <p className="step-hint">We found {matches.length} claims for that policy — pick yours:</p>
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

      {claim ? <ClaimStatus claim={claim} /> : null}

      {!claim && !matches && !loading && !error ? (
        <EmptyState
          title="Your claim, explained as it moves."
          hint="Enter the claim ID from your confirmation, or your policy number."
        />
      ) : null}
    </div>
  )
}

function ClaimStatus({ claim }) {
  const guide = STATUS_GUIDE[claim.status] || {
    label: words(claim.status),
    tone: 'neutral',
    doing: 'Your claim is being handled.',
    needed: 'Nothing from you right now.',
    next: "We'll keep you updated here.",
  }
  const missingDocs = (claim.documents || []).filter((d) => !d.provided)
  const grossTotal = (claim.estimate_lines || []).reduce((s, l) => s + l.amount_inr, 0)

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
          {claim.estimated_payable_inr != null ? (
            <p className="reassure">Recorded payable on your claim: {inr(claim.estimated_payable_inr)}</p>
          ) : (
            <p className="step-hint">
              The final payable amount is worked out by our team using your policy's terms — you'll
              see it here once review completes.
            </p>
          )}
        </section>
      ) : null}

      <section className="status-section">
        <h3>Your claim's journey so far</h3>
        <ol className="timeline">
          {[...(claim.events || [])].reverse().map((event, i) => (
            <li key={`${event.created_at}-${i}`} className="timeline-item">
              <p className="timeline-meta">
                <span className="mono">{datetime(event.created_at)}</span>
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

function friendlyEvent(event) {
  if (event.kind === 'FILED') return 'Claim filed'
  if (event.kind === 'NOTE') return 'Update from our team'
  if (event.kind === 'STATUS_CHANGED') {
    const from = STATUS_GUIDE[event.from_status]?.label || words(event.from_status)
    const to = STATUS_GUIDE[event.to_status]?.label || words(event.to_status)
    return `${from} → ${to}`
  }
  return words(event.kind)
}
