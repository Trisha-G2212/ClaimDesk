import { CLAIM_TYPES, STATUS_ORDER, STATUS_META, REVIEW_STATUSES } from '../status.js'
import { date, words } from '../format.js'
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
    filters.q || filters.status || filters.claim_type || filters.sort !== 'created_at'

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
                  onFilters({ q: '', status: '', claim_type: '', sort: 'created_at', order: 'desc' })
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
              <span className="row-date">{date(claim.incident_date)}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
