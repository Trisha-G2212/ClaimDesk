/**
 * Command centre (Stage 11): the morning overview an ops lead actually wants
 * before opening the queue — what needs a human today, where the money sits,
 * and how work is flowing. Every number comes from GET /api/summary and every
 * list row from GET /api/claims; the dashboard computes nothing itself.
 *
 * Click-throughs are real filters: a single-status card or chart segment
 * opens the queue with that filter applied. Metrics that no single status can
 * express (needs review, SLA breaches) scroll to the urgent list instead —
 * an affordance that fakes a filter would be worse than none.
 */
import { useEffect, useState } from 'react'
import { fetchSummary, fetchClaims } from '../api.js'
import { inr, words, date } from '../format.js'
import { STATUS_META, CLAIM_TYPES, REVIEW_STATUSES } from '../status.js'
import Icon from './Icon.jsx'
import StatusBadge from './StatusBadge.jsx'
import Loading from './Loading.jsx'
import ErrorNote from './ErrorNote.jsx'
import EmptyState from './EmptyState.jsx'

// Donut geometry: one circle, per-segment dash lengths along the rim.
const R = 56
const CIRC = 2 * Math.PI * R

const TONE_COLOR = {
  neutral: 'var(--ink-300)',
  amber: 'var(--amber)',
  ink: 'var(--ink-500)',
  deep: 'var(--forest)',
  good: 'var(--emerald)',
  done: 'var(--forest)',
  bad: 'var(--red)',
  faded: 'var(--line-strong)',
}

export default function Dashboard({ onFilter, onOpenClaim }) {
  const [summary, setSummary] = useState(null)
  const [urgent, setUrgent] = useState(null)
  const [assessments, setAssessments] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)
  const [tick, setTick] = useState(0)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    Promise.all([fetchSummary(), fetchClaims({ limit: 200 })])
      .then(([sum, rows]) => {
        if (cancelled) return
        setSummary(sum)
        const flagged = rows.filter(
          (c) => REVIEW_STATUSES.includes(c.status) || c.status === 'DOCS_PENDING',
        )
        setUrgent(flagged)
        // the garage-assessment worklist: nothing costed yet
        setAssessments(rows.filter((c) => !c.has_estimate))
        setError(null)
      })
      .catch((err) => !cancelled && setError(err))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [tick])

  if (loading) return <Loading label="Reading the desks…" />
  if (error) {
    return (
      <div className="dash">
        <ErrorNote message={error.message} onRetry={() => setTick((n) => n + 1)} />
      </div>
    )
  }
  if (!summary || summary.total === 0) {
    return (
      <div className="dash">
        <EmptyState
          title="No claims yet"
          hint="As soon as a customer files, the numbers appear here."
        />
      </div>
    )
  }

  const breaches = summary.sla_breach_claim_ids.length
  const maxType = Math.max(...CLAIM_TYPES.map((t) => summary.by_type[t] || 0), 1)
  const maxDay = Math.max(...summary.trend.map((d) => d.count), 1)
  const trendLabel = (iso) => date(iso).slice(0, 6) // "30 Nov"

  // single-status stat cards open the queue with that exact filter
  const cards = [
    { label: 'Total claims', value: summary.total, icon: 'file', filter: {} },
    { label: 'Active', value: summary.active, icon: 'clock', filter: {} },
    {
      label: 'Needs review',
      value: summary.needs_review,
      icon: 'alert',
      tone: summary.needs_review ? 'amber' : '',
      anchor: 'urgent',
    },
    {
      label: 'Awaiting assessment',
      value: summary.pending_assessment,
      icon: 'wrench',
      tone: summary.pending_assessment ? 'amber' : '',
      anchor: 'assessments',
    },
    { label: 'Fast-tracked', value: summary.fast_track, icon: 'bolt', filter: { status: 'FAST_TRACK_APPROVED' } },
    { label: 'Docs pending', value: summary.docs_pending, icon: 'file', filter: { status: 'DOCS_PENDING' } },
    { label: 'Settled', value: summary.settled, icon: 'check', filter: { status: 'SETTLED' } },
    {
      label: 'SLA breaches',
      value: breaches,
      icon: 'alert',
      tone: breaches ? 'bad' : '',
      anchor: 'urgent',
    },
  ]

  const statusSegments = Object.entries(summary.by_status).map(([status, count], i, all) => {
    const prior = all.slice(0, i).reduce((acc, [, n]) => acc + n, 0)
    return {
      status,
      count,
      len: (count / summary.total) * CIRC,
      offset: (prior / summary.total) * CIRC,
      color: TONE_COLOR[STATUS_META[status]?.tone] || TONE_COLOR.neutral,
    }
  })

  return (
    <div className="dash">
      <header className="dash-head">
        <div>
          <p className="dash-kicker">Command centre</p>
          <h1>The desks, at a glance</h1>
        </div>
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => setTick((n) => n + 1)}>
          Refresh
        </button>
      </header>

      {/* the money band: totals straight from /api/summary, never recomputed */}
      <div className="dash-hero">
        <div className="dash-hero-main">
          <p className="dash-hero-kicker">Money on the desk</p>
          <p className="dash-hero-num">{inr(summary.estimated_payable_total)}</p>
          <p className="dash-hero-sub">
            estimated payouts across {summary.active} active claim{summary.active === 1 ? '' : 's'}
          </p>
        </div>
        <div className="dash-hero-side">
          <span className="dash-hero-chip">
            <Icon name="check" size={14} /> {inr(summary.settled_paid_total)} paid on settled
          </span>
          <span className={`dash-hero-chip${breaches ? ' is-bad' : ''}`}>
            <Icon name="alert" size={14} /> {breaches} SLA breach{breaches === 1 ? '' : 'es'}
          </span>
        </div>
      </div>

      <div className="dash-stats">
        {cards.map((card) => (
          <button
            key={card.label}
            type="button"
            className={`stat-card${card.tone ? ` stat-${card.tone}` : ''}${card.filter || card.anchor ? ' is-link' : ''}`}
            onClick={() => {
              if (card.filter) onFilter(card.filter)
              if (card.anchor) {
                document.getElementById('urgent')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
              }
            }}
          >
            <Icon name={card.icon} size={16} />
            <span className={`stat-value${card.small ? ' stat-money' : ''}`}>{card.value}</span>
            <span className="stat-name">{card.label}</span>
            {card.sub ? <span className="stat-sub">{card.sub}</span> : null}
          </button>
        ))}
      </div>

      <div className="dash-charts">
        <section className="card">
          <div className="section-head">
            <h2>Status distribution</h2>
            <span className="section-aside">{summary.total} claims</span>
          </div>
          <div className="donut-wrap">
            <svg viewBox="0 0 140 140" className="donut" role="img" aria-label="Claims by status">
              {statusSegments.map((seg) => (
                <circle
                  key={seg.status}
                  cx="70"
                  cy="70"
                  r={R}
                  fill="none"
                  stroke={seg.color}
                  strokeWidth="18"
                  strokeDasharray={`${Math.max(seg.len - 3, 0.5)} ${CIRC}`}
                  strokeDashoffset={-seg.offset}
                  transform="rotate(-90 70 70)"
                  className="donut-seg"
                  onClick={() => onFilter({ status: seg.status })}
                >
                  <title>
                    {STATUS_META[seg.status]?.label || seg.status}: {seg.count}
                  </title>
                </circle>
              ))}
              <text x="70" y="66" className="donut-num">
                {summary.total}
              </text>
              <text x="70" y="82" className="donut-cap">
                claims
              </text>
            </svg>
            <ul className="donut-legend">
              {statusSegments.map((seg) => (
                <li key={seg.status}>
                  <button type="button" onClick={() => onFilter({ status: seg.status })}>
                    <span className="legend-dot" style={{ background: seg.color }} />
                    <span className="legend-label">{STATUS_META[seg.status]?.label || words(seg.status)}</span>
                    <span className="legend-count">{seg.count}</span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className="card">
          <div className="section-head">
            <h2>Claim types</h2>
            <span className="section-aside">click to filter</span>
          </div>
          <ul className="typebars">
            {CLAIM_TYPES.map((type) => {
              const count = summary.by_type[type] || 0
              return (
                <li key={type}>
                  <button type="button" onClick={() => onFilter({ claim_type: type })}>
                    <span className="typebar-label">{words(type)}</span>
                    <span className="typebar-track">
                      <span className="typebar-fill" style={{ width: `${(count / maxType) * 100}%` }} />
                    </span>
                    <span className="typebar-count">{count}</span>
                  </button>
                </li>
              )
            })}
          </ul>
          <div className="section-head" style={{ marginTop: 'var(--space-5)' }}>
            <h2>Filing trend</h2>
            <span className="section-aside">last 30 days</span>
          </div>
          <div className="trend" role="img" aria-label="Claims filed per day, last 30 days">
            {summary.trend.map((day) => (
              <span
                key={day.date}
                className={`trend-col${day.count ? '' : ' is-empty'}`}
                style={{ height: `${Math.max((day.count / maxDay) * 100, 4)}%` }}
                title={`${trendLabel(day.date)}: ${day.count} filed`}
              />
            ))}
          </div>
        </section>
      </div>

      <section className="card" id="assessments">
        <div className="section-head">
          <h2>Garage assessments waiting</h2>
          <span className="section-aside">
            {assessments.length} claim{assessments.length === 1 ? '' : 's'} without a costed estimate
          </span>
        </div>
        {assessments.length === 0 ? (
          <p className="section-empty">Every claim has an estimate on record.</p>
        ) : (
          <ul className="assess-list">
            {assessments.map((claim) => (
              <li key={claim.claim_id}>
                <button type="button" onClick={() => onOpenClaim(claim.claim_id)}>
                  <span className="urgent-id mono">{claim.claim_id}</span>
                  <span className="assess-vehicle">
                    {claim.policy.make} {claim.policy.model}
                    <span className="mono">{claim.policy.vehicle_registration}</span>
                  </span>
                  <span className="assess-garage">
                    {claim.garage.name}
                    <span className={claim.garage.network ? 'net net-yes' : 'net net-no'}>
                      {claim.garage.network ? 'network' : 'non-network'}
                    </span>
                  </span>
                  <span className="assess-wait">estimate not recorded</span>
                  <Icon name="arrow" size={15} />
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card" id="urgent">
        <div className="section-head">
          <h2>Needs a human today</h2>
          <span className="section-aside">
            {urgent.length} claim{urgent.length === 1 ? '' : 's'} in review or waiting on documents
          </span>
        </div>
        {urgent.length === 0 ? (
          <p className="section-empty">Nothing is waiting on a person — the queue is clear.</p>
        ) : (
          <ul className="urgent-list">
            {urgent.map((claim) => (
              <li key={claim.claim_id}>
                <button type="button" onClick={() => onOpenClaim(claim.claim_id)}>
                  <span className="urgent-id mono">{claim.claim_id}</span>
                  <span className="urgent-policy">
                    {claim.policy.policy_number} · {claim.policy.make} {claim.policy.model}
                  </span>
                  <StatusBadge status={claim.status} />
                  <span className="urgent-type">{words(claim.claim_type)}</span>
                  <Icon name="arrow" size={15} />
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}
