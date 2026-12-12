import { CLAIM_TYPES, STATUS_ORDER, STATUS_META, REVIEW_STATUSES } from '../status.js'
import { date, words, inr } from '../format.js'
import Icon from './Icon.jsx'
import StatusBadge from './StatusBadge.jsx'
import EmptyState from './EmptyState.jsx'
import Loading from './Loading.jsx'
import ErrorNote from './ErrorNote.jsx'

/**
 * Claims queue: scannable rows, real filters, counts derived from API data.
 * Rows are buttons — keyboard selectable, no hidden click targets.
 */
export default function QueuePanel({
  claims,
  filters,
  onFilters,
  loading,
  error,
  onRetry,
  selectedId,
  onSelect,
}) {
  const shown = claims ? claims.length : 0
  const filtered =
    filters.q ||
    filters.status ||
    filters.claim_type ||
    filters.needs_estimate ||
    filters.sort !== 'created_at'

  // Actionable summary counts, derived from the loaded queue (API data, not
  // invented): clicking a card applies the matching real filter.
  const counts = { review: 0, docs: 0, money: 0, assess: 0, all: shown }
  for (const c of claims || []) {
    if (REVIEW_STATUSES.includes(c.status)) counts.review += 1
    else if (c.status === 'DOCS_PENDING') counts.docs += 1
    else if (['FAST_TRACK_APPROVED', 'APPROVED', 'SETTLED'].includes(c.status)) counts.money += 1
    if (!c.has_estimate) counts.assess += 1
  }
  const strip = [
    { label: 'All in queue', count: counts.all, icon: 'file', tone: '' },
    { label: 'Needs review', count: counts.review, icon: 'alert', tone: 'amber' },
    { label: 'Awaiting assessment', count: counts.assess, icon: 'clock', tone: '' },
    { label: 'Docs pending', count: counts.docs, icon: 'file', tone: '' },
    { label: 'On track to pay', count: counts.money, icon: 'check', tone: 'good' },
  ]

  return (
    <div className="queue">
      <div className="queue-controls">
        <input
          type="search"
          className="control control-search"
          placeholder="Search claim ID, policy or registration…"
          aria-label="Search claims"
          value={filters.q}
          onChange={(e) => onFilters({ ...filters, q: e.target.value })}
        />
        <div className="queue-controls-row">
          <select
            className="control"
            aria-label="Filter by status"
            value={filters.status}
            onChange={(e) => onFilters({ ...filters, status: e.target.value })}
          >
            <option value="">All statuses</option>
            {STATUS_ORDER.map((s) => (
              <option key={s} value={s}>
                {STATUS_META[s].label}
              </option>
            ))}
          </select>
          <select
            className="control"
            aria-label="Filter by claim type"
            value={filters.claim_type}
            onChange={(e) => onFilters({ ...filters, claim_type: e.target.value })}
          >
            <option value="">All types</option>
            {CLAIM_TYPES.map((t) => (
              <option key={t} value={t}>
                {words(t)}
              </option>
            ))}
          </select>
          <select
            className="control"
            aria-label="Sort claims"
            value={`${filters.sort}:${filters.order}`}
            onChange={(e) => {
              const [sort, order] = e.target.value.split(':')
              onFilters({ ...filters, sort, order })
            }}
          >
            <option value="created_at:desc">Newest first</option>
            <option value="created_at:asc">Oldest first</option>
            <option value="incident_date:desc">Incident, latest</option>
            <option value="incident_date:asc">Incident, earliest</option>
            <option value="status:asc">Status A–Z</option>
            <option value="claim_id:asc">Claim ID</option>
          </select>
        </div>
        <div className="queue-strip" role="group" aria-label="Queue summary">
          {strip.map((s) => {
            const active =
              (s.label === 'Awaiting assessment' && filters.needs_estimate === 'true') ||
              (s.label === 'All in queue' && !filters.needs_estimate)
            return (
              <button
                key={s.label}
                type="button"
                className={`stat${s.tone ? ` stat-${s.tone}` : ''}${active ? ' is-active' : ''}`}
                onClick={() =>
                  onFilters({ ...filters, needs_estimate: s.label === 'Awaiting assessment' ? 'true' : '' })
                }
              >
                <Icon name={s.icon} size={15} />
                <span className="stat-count">{s.count}</span>
                <span className="stat-label">{s.label}</span>
              </button>
            )
          })}
        </div>
      </div>

      <p className="queue-count" role="status">
        {loading && !claims
          ? 'Reading the queue…'
          : `${shown} claim${shown === 1 ? '' : 's'} shown`}
      </p>

      {error ? <ErrorNote message={error.message} onRetry={onRetry} /> : null}

      {!error && claims && claims.length === 0 ? (
        <EmptyState
          title={filtered ? 'No claims match these filters.' : 'No claims in the queue yet.'}
          hint={
            filtered
              ? 'Try a different status, type or search — or clear everything.'
              : 'New claims filed by customers appear here instantly.'
          }
          action={
            filtered ? (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() =>
                  onFilters({ q: '', status: '', claim_type: '', needs_estimate: '', sort: 'created_at', order: 'desc' })
                }
              >
                Clear filters
              </button>
            ) : null
          }
        />
      ) : null}

      {loading && !claims ? <Loading label="Loading queue…" /> : null}

      <ul className="queue-list">
        {(claims || []).map((claim) => (
          <li key={claim.claim_id}>
            <button
              type="button"
              className={`queue-row${selectedId === claim.claim_id ? ' is-selected' : ''}${
                REVIEW_STATUSES.includes(claim.status) ? ' needs-review' : ''
              }`}
              aria-current={selectedId === claim.claim_id ? 'true' : undefined}
              onClick={() => onSelect(claim.claim_id)}
            >
              <span className="row-id">
                {claim.claim_id}
                {REVIEW_STATUSES.includes(claim.status) ? (
                  <span className="row-review-tag">review</span>
                ) : null}
                {!claim.has_estimate ? <span className="row-assess-tag">assessment</span> : null}
              </span>
              <StatusBadge status={claim.status} size="sm" />
              <span className="row-type">{words(claim.claim_type)}</span>
              <span className="row-policy">
                <strong>{claim.policy.policy_number}</strong>
                <span>{claim.policy.vehicle_registration}</span>
              </span>
              <span className="row-garage">
                {claim.garage.name}
                <span className={claim.garage.network ? 'net net-yes' : 'net net-no'}>
                  {claim.garage.network ? 'network' : 'non-network'}
                </span>
              </span>
              <span className="row-money mono">
                {claim.has_estimate ? (claim.estimated_payable_inr != null ? inr(claim.estimated_payable_inr) : '—') : 'awaiting garage'}
              </span>
              <span className="row-date">{date(claim.incident_date)}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
