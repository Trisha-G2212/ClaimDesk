import { useState } from 'react'
import { addNote, updateStatus, updateEstimate } from '../api.js'
import { inr, date, datetime, words } from '../format.js'
import { STATUS_META, STATUS_ORDER, REVIEW_STATUSES } from '../status.js'
import StatusBadge from './StatusBadge.jsx'
import Icon from './Icon.jsx'
import Loading from './Loading.jsx'
import ErrorNote from './ErrorNote.jsx'
import Section from './Section.jsx'

/**
 * One-screen review workspace: policy, incident, garage, documents, estimate,
 * history — and the two ops actions. Everything the case needs, no paging.
 */
export default function DetailPanel({ claimId, detail, loading, error, onRetry, onMutated, onBack }) {
  return (
    <div className="detail">
      <button type="button" className="btn btn-ghost btn-sm detail-back" onClick={onBack}>
        ← Queue
      </button>

      {error ? <ErrorNote message={error.message} onRetry={onRetry} /> : null}
      {loading && !detail ? <Loading label="Opening claim…" /> : null}
      {!error && !loading && !detail ? (
        <p className="detail-placeholder">Select a claim from the queue to review it here.</p>
      ) : null}

      {detail ? <ClaimReview key={detail.claim_id} detail={detail} onMutated={onMutated} /> : null}
    </div>
  )
}

function ClaimReview({ detail, onMutated }) {
  const [actionError, setActionError] = useState(null)
  const [saving, setSaving] = useState(false)

  async function run(action) {
    setSaving(true)
    setActionError(null)
    try {
      await action()
      await onMutated(detail.claim_id)
    } catch (err) {
      setActionError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <article className="review">
      <header className="review-head">
        <div>
          <p className="review-kicker">{detail.policy.make} {detail.policy.model} · {words(detail.claim_type)}</p>
          <h1>{detail.claim_id}</h1>
          <p className="review-sub">Incident {date(detail.incident_date)} · Filed {datetime(detail.created_at)}</p>
        </div>
        <StatusBadge status={detail.status} />
      </header>

      <DecisionBanner detail={detail} />

      <ActionBar detail={detail} saving={saving} run={run} error={actionError} />

      <div className="review-grid">
        <Section title="Policy & coverage">
          <dl className="facts">
            <div><dt>Policy</dt><dd className="mono">{detail.policy.policy_number}</dd></div>
            <div><dt>Vehicle</dt><dd>{detail.policy.make} {detail.policy.model} · <span className="mono">{detail.policy.vehicle_registration}</span></dd></div>
            <div><dt>First registered</dt><dd>{date(detail.policy.first_registration_date)}</dd></div>
            <div><dt>Cover window</dt><dd>{date(detail.policy.start_date)} – {date(detail.policy.end_date)}</dd></div>
            <div><dt>IDV</dt><dd>{inr(detail.policy.idv_inr)}</dd></div>
            <div><dt>Zero-dep add-on</dt><dd>{detail.policy.zero_dep_addon ? 'Yes' : 'No'}</dd></div>
            <div><dt>NCB at stake</dt><dd>{detail.policy.ncb_percent}% of {inr(detail.policy.base_od_premium_inr)} premium</dd></div>
          </dl>
        </Section>

        <Section title="Incident & garage">
          <dl className="facts">
            <div><dt>Incident date</dt><dd>{date(detail.incident_date)}</dd></div>
            <div><dt>Reported</dt><dd>{datetime(detail.reported_at)}</dd></div>
            <div><dt>Garage</dt><dd>{detail.garage.name}, {detail.garage.city}</dd></div>
            <div>
              <dt>Repair mode</dt>
              <dd className={detail.garage.network ? 'net-yes' : 'net-no'}>
                {detail.garage.network ? 'Network · cashless' : 'Non-network · customer pays, then reimbursement'}
              </dd>
            </div>
          </dl>
          <p className="narrative">{detail.description}</p>
        </Section>

        <Section title="Documents">
          <ul className="docs">
            {detail.documents.map((doc) => (
              <li key={doc.doc_type} className={doc.provided ? 'doc doc-have' : 'doc doc-missing'}>
                <span className="doc-mark" aria-hidden="true">{doc.provided ? '✓' : '✗'}</span>
                <span className="doc-name">{words(doc.doc_type)}</span>
                <span className="doc-state">{doc.provided ? 'On file' : 'Missing'}</span>
              </li>
            ))}
          </ul>
        </Section>

        <Section
          title="Repair estimate"
          aside={
            detail.estimate_lines.length > 0 ? <span className="section-aside">gross, before depreciation</span> : null
          }
        >
          <EstimateEditor detail={detail} saving={saving} run={run} />
        </Section>

        <Section title="History" aside={<span className="section-aside">audit trail</span>}>
          <ol className="timeline">
            {[...detail.events].reverse().map((event, i) => (
              <li key={`${event.created_at}-${i}`} className="timeline-item">
                <p className="timeline-meta">
                  <span className="mono">{datetime(event.created_at)}</span>
                  <span className={`actor actor-${event.actor.toLowerCase()}`}>
                    {event.actor === 'SYSTEM' ? 'Automated' : event.actor}
                  </span>
                  <span className="timeline-kind">
                    {event.kind === 'STATUS_CHANGED'
                      ? `${words(event.from_status || '—')} → ${words(event.to_status)}`
                      : words(event.kind)}
                  </span>
                </p>
                {event.note ? <p className="timeline-note">{event.note}</p> : null}
              </li>
            ))}
          </ol>
        </Section>

        <PayoutSection detail={detail} />
        <SlaSection detail={detail} />
        <NotificationsSection detail={detail} />
      </div>
    </article>
  )
}

/** The engine's verdict up top: matched rule, one-line outcome, risk flags.
 *  Claims awaiting a human get the amber review treatment. */
function DecisionBanner({ detail }) {
  const decision = detail.flags
  if (!decision) return null
  const needsReview = REVIEW_STATUSES.includes(detail.status)
  const flags = decision.flags || []
  return (
    <div className={`decision${needsReview ? ' decision-review' : ''}`} role="status">
      <div className="decision-head">
        <span className="decision-rule mono">{decision.matched_rule}</span>
        <Icon
          name={needsReview ? 'alert' : 'bolt'}
          size={16}
          className={needsReview ? 'decision-icon' : 'decision-icon ok'}
        />
        <span className="decision-title">
          {needsReview ? 'Needs human review — automated triage says:' : 'Automated triage says:'}
        </span>
      </div>
      <p className="decision-outcome">{decision.rule_outcome}</p>
      {flags.length > 0 ? (
        <ul className="flag-list" aria-label="Risk flags">
          {flags.map((flag) => (
            <li key={flag} className="flag-chip">{words(flag)}</li>
          ))}
        </ul>
      ) : (
        <p className="decision-noflags">No risk flags.</p>
      )}
    </div>
  )
}

/** Itemised payout calculation exactly as the engine computed it (Part A):
 *  per-line depreciation, deductible, IDV cap / ₹0 floor, final estimate. */
function PayoutSection({ detail }) {
  const breakdown = detail.flags?.payout_breakdown
  if (!breakdown) return null
  const money = (v) =>
    Number.isInteger(v)
      ? inr(v)
      : `₹${v.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
  return (
    <Section
      title="Payout calculation"
      aside={<span className="section-aside">automated, Part A rules</span>}
    >
      {breakdown.theft ? (
        <p className="payout-note">
          Theft claim: the payout is the IDV minus the compulsory deductible —
          estimate lines do not apply.
        </p>
      ) : breakdown.lines.length === 0 ? (
        <p className="payout-note">No estimate lines yet — nothing to depreciate.</p>
      ) : (
        <div className="payout-scroll">
        <table className="lines payout-lines">
          <thead>
            <tr>
              <th scope="col">Part</th>
              <th scope="col">Type</th>
              <th scope="col" className="num">Gross</th>
              <th scope="col" className="num">Dep %</th>
              <th scope="col" className="num">Depreciation</th>
              <th scope="col" className="num">After dep.</th>
            </tr>
          </thead>
          <tbody>
            {breakdown.lines.map((line, i) => (
              <tr key={`${line.part}-${i}`}>
                <td>{line.part}</td>
                <td className="muted">{words(line.part_type)}</td>
                <td className="num mono">{money(line.gross_inr)}</td>
                <td className="num mono">{line.depreciation_percent}%</td>
                <td className="num mono">−{money(line.depreciation_inr)}</td>
                <td className="num mono">{money(line.payable_inr)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row" colSpan={4}>Subtotal after depreciation</th>
              <td className="num mono" colSpan={2}>{money(breakdown.subtotal_after_depreciation_inr)}</td>
            </tr>
            <tr>
              <th scope="row" colSpan={4}>Compulsory deductible</th>
              <td className="num mono" colSpan={2}>−{inr(breakdown.deductible_inr)}</td>
            </tr>
            {breakdown.capped ? (
              <tr>
                <th scope="row" colSpan={4}>Capped at IDV</th>
                <td className="num mono" colSpan={2}>{inr(breakdown.idv_cap_inr)}</td>
              </tr>
            ) : null}
            {breakdown.floored ? (
              <tr>
                <th scope="row" colSpan={4}>Floor applied</th>
                <td className="num mono" colSpan={2}>₹0</td>
              </tr>
            ) : null}
            <tr className="payable">
              <th scope="row" colSpan={4}>Estimated payout</th>
              <td className="num mono" colSpan={2}>{inr(breakdown.estimated_payable_inr)}</td>
            </tr>
          </tfoot>
        </table>
        </div>
      )}
      {breakdown.zero_dep_applied ? (
        <p className="payout-note">Zero-dep add-on used — no depreciation applied (M-5).</p>
      ) : breakdown.theft ? null : (
        <p className="payout-note muted">{breakdown.zero_dep_reason}</p>
      )}
    </Section>
  )
}

/** The B5 clock for this claim, computed by the backend (sla_deadlines). */
function SlaSection({ detail }) {
  const sla = detail.sla
  if (!sla) return null
  return (
    <Section title="SLA clock" aside={<span className="section-aside">rule {sla.rule}</span>}>
      <dl className="facts">
        {sla.reminders_sent != null ? (
          <div>
            <dt>Reminders sent</dt>
            <dd>{sla.reminders_sent} of {sla.reminder_limit}</dd>
          </div>
        ) : null}
        {sla.next_reminder_at ? (
          <div>
            <dt>Next reminder (72h rule)</dt>
            <dd className="mono">{datetime(sla.next_reminder_at)}</dd>
          </div>
        ) : null}
        {sla.auto_close_at ? (
          <div>
            <dt>Auto-close deadline (15d rule)</dt>
            <dd className="mono">{datetime(sla.auto_close_at)}</dd>
          </div>
        ) : null}
        {sla.breach_at ? (
          <div>
            <dt>SLA breach (48h rule)</dt>
            <dd className="mono">
              {datetime(sla.breach_at)}
              {sla.breach_alerted ? ' · ops lead alerted' : ' · not yet breached'}
            </dd>
          </div>
        ) : null}
      </dl>
    </Section>
  )
}

/** B4 outbox history: what automation told whom, when. */
function NotificationsSection({ detail }) {
  if (!detail.notifications?.length) return null
  return (
    <Section title="Notifications" aside={<span className="section-aside">outbox</span>}>
      <ol className="timeline">
        {[...detail.notifications].reverse().map((n, i) => (
          <li key={`${n.created_at}-${i}`} className="timeline-item">
            <p className="timeline-meta">
              <span className="mono">{datetime(n.created_at)}</span>
              <span className="actor actor-ops">{words(n.template)}</span>
              <span className="timeline-kind">to {words(n.recipient)}</span>
            </p>
          </li>
        ))}
      </ol>
    </Section>
  )
}

/** Ops repair assessment: edit the itemised estimate; saving re-runs the
 *  deterministic engine server-side — status, flags and payout update in
 *  one transaction and the audit trail records the change. Shows the
 *  reported scope (damaged parts, garage) so the handler prices the same
 *  work, and keeps the history of every saved revision. */
function EstimateEditor({ detail, saving, run }) {
  const [rows, setRows] = useState(
    detail.estimate_lines.map((line) => ({ part: line.part, part_type: line.part_type, amount_inr: line.amount_inr })),
  )
  const [note, setNote] = useState('')
  const [source, setSource] = useState(detail.estimate_source || 'garage_manual')
  const [open, setOpen] = useState(false)
  const gross = rows.reduce((sum, r) => sum + (Number(r.amount_inr) || 0), 0)
  const reported = detail.damaged_parts || []
  const revisions = detail.estimate_revisions || []
  const lastRevision = revisions[revisions.length - 1]
  const locked = TERMINAL_STATUSES.includes(detail.status)

  function setRow(index, patch) {
    setRows((rs) => rs.map((row, i) => (i === index ? { ...row, ...patch } : row)))
  }

  function save() {
    const lines = rows
      .filter((r) => r.part.trim() && Number(r.amount_inr) > 0)
      .map((r) => ({ part: r.part.trim(), part_type: r.part_type, amount_inr: Math.round(Number(r.amount_inr)) }))
    run(async () => {
      await updateEstimate(detail.claim_id, lines, note, source)
      setOpen(false)
      setNote('')
    })
  }

  const reportedScope = (
    <div className="est-context">
      <p className="est-context-title">Reported scope</p>
      <p className="est-context-line">
        {reported.length > 0 ? (
          reported.map((part) => (
            <span key={part} className="est-part-chip">{part}</span>
          ))
        ) : (
          <span className="est-context-muted">no damaged components recorded at filing</span>
        )}
      </p>
      <p className="est-context-line">
        Garage: <strong>{detail.garage.name}</strong>{' '}
        <span className={detail.garage.network ? 'net net-yes' : 'net net-no'}>
          {detail.garage.network ? 'network' : 'non-network'}
        </span>
      </p>
    </div>
  )

  if (!open) {
    return (
      <>
        {reportedScope}
        {rows.length === 0 ? (
          <div className="est-awaiting">
            <Icon name="wrench" size={18} />
            <p>
              Awaiting garage assessment — no estimate on record. The customer sees
              a provisional figure only; the payable amount is set once this quote is entered.
            </p>
          </div>
        ) : (
          <table className="lines">
            <thead>
              <tr><th scope="col">Part</th><th scope="col">Type</th><th scope="col" className="num">Amount</th></tr>
            </thead>
            <tbody>
              {rows.map((line, i) => (
                <tr key={`${line.part}-${i}`}>
                  <td>{line.part}</td>
                  <td className="muted">{words(line.part_type)}</td>
                  <td className="num mono">{inr(line.amount_inr)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr>
                <th scope="row" colSpan={2}>Garage estimate (gross)</th>
                <td className="num mono">{inr(gross)}</td>
              </tr>
              {detail.estimated_payable_inr != null ? (
                <tr className="payable">
                  <th scope="row" colSpan={2}>Insurance estimated payout</th>
                  <td className="num mono">{inr(detail.estimated_payable_inr)}</td>
                </tr>
              ) : null}
            </tfoot>
          </table>
        )}
        {lastRevision ? (
          <p className="est-revision-note">
            {revisions.length} saved revision{revisions.length === 1 ? '' : 's'} · last{' '}
            <span className="mono">{datetime(lastRevision.at)}</span> · source {words(lastRevision.source)}
          </p>
        ) : null}
        {revisions.length > 1 ? (
          <details className="est-revisions">
            <summary>Revision history</summary>
            <ol className="timeline">
              {[...revisions].reverse().map((rev, i) => (
                <li key={`${rev.at}-${i}`} className="timeline-item">
                  <p className="timeline-meta">
                    <span className="mono">{datetime(rev.at)}</span>
                    <span className="actor actor-ops">{words(rev.source)}</span>
                    <span className="timeline-kind">
                      {rev.lines} line{rev.lines === 1 ? '' : 's'} · gross {inr(rev.gross_inr)} → payable{' '}
                      {inr(rev.payable_inr)}
                    </span>
                  </p>
                  {rev.matched_rule ? <p className="timeline-note mono">{rev.matched_rule}</p> : null}
                  {rev.note ? <p className="timeline-note">{rev.note}</p> : null}
                </li>
              ))}
            </ol>
          </details>
        ) : null}
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={() => {
            setSource(detail.estimate_source || 'garage_manual')
            setOpen(true)
          }}
          disabled={locked}
        >
          {rows.length === 0 ? 'Record garage estimate' : 'Edit estimate'} <Icon name="arrow" size={14} />
        </button>
        {locked ? (
          <p className="est-locked">Claim finalised — estimates are locked. Reopen via a status change first.</p>
        ) : null}
      </>
    )
  }

  return (
    <div className="est-editor">
      {reportedScope}
      <p className="est-hint">Add each line from the garage's quote. Saving re-runs the rules engine — status and payout update immediately.</p>
      {rows.map((row, i) => (
        <div className="est-row" key={i}>
          <input
            className="control est-part"
            placeholder="Part, e.g. Front bumper"
            value={row.part}
            onChange={(e) => setRow(i, { part: e.target.value })}
          />
          <select className="control est-type" value={row.part_type} onChange={(e) => setRow(i, { part_type: e.target.value })}>
            {PART_TYPES.map((t) => (
              <option key={t} value={t}>{words(t)}</option>
            ))}
          </select>
          <input
            className="control est-amount"
            type="number"
            min="1"
            placeholder="₹"
            value={row.amount_inr || ''}
            onChange={(e) => setRow(i, { amount_inr: e.target.value })}
          />
          <button type="button" className="est-remove" aria-label={`Remove ${row.part || 'line'}`} onClick={() => setRows((rs) => rs.filter((_, j) => j !== i))}>
            ✕
          </button>
        </div>
      ))}
      <div className="est-editor-foot">
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => setRows((rs) => [...rs, { part: '', part_type: 'metal', amount_inr: '' }])}>
          + Add line
        </button>
        <label className="est-source">
          <span>Assessment source</span>
          <select className="control" value={source} onChange={(e) => setSource(e.target.value)}>
            <option value="garage_manual">Garage quote — entered</option>
            <option value="garage_email">Garage email</option>
            <option value="garage_phone">Garage phone</option>
            <option value="workshop_portal">Workshop portal import</option>
          </select>
        </label>
      </div>
      <input
        className="control"
        placeholder="Optional note for the audit trail…"
        value={note}
        onChange={(e) => setNote(e.target.value)}
      />
      <div className="est-totals" aria-live="polite">
        <span>Garage estimate <strong className="mono">{inr(gross)}</strong></span>
        <span className="est-totals-sep" aria-hidden="true">→</span>
        <span>after depreciation + deductible, the engine sets the payout</span>
      </div>
      <div className="est-actions">
        <button type="button" className="btn btn-primary" onClick={save} disabled={saving || rows.every((r) => !r.part.trim())}>
          {saving ? 'Re-running engine…' : `Save & recalculate (${inr(gross)} gross)`}
        </button>
        <button type="button" className="btn btn-ghost" onClick={() => setOpen(false)} disabled={saving}>
          Cancel
        </button>
      </div>
    </div>
  )
}

// Closed claims lock their money history (mirrors app.domain.TERMINAL_STATUSES).
const TERMINAL_STATUSES = ['SETTLED', 'REJECTED', 'AUTO_CLOSED']

// Part types exactly as the engine's M-4 vocabulary (app.domain.PART_TYPES).
const PART_TYPES = ['plastic', 'rubber', 'fibreglass', 'glass', 'paint', 'labour', 'metal']

function ActionBar({ detail, saving, run, error }) {
  const [nextStatus, setNextStatus] = useState('')
  const [statusNote, setStatusNote] = useState('')
  const [note, setNote] = useState('')

  return (
    <div className="actions">
      <div className="action-block">
        <label className="action-label" htmlFor="next-status">Change status</label>
        <div className="action-row">
          <select
            id="next-status"
            className="control"
            value={nextStatus}
            onChange={(e) => setNextStatus(e.target.value)}
            disabled={saving}
          >
            <option value="">Choose status…</option>
            {STATUS_ORDER.filter((s) => s !== detail.status).map((s) => (
              <option key={s} value={s}>{STATUS_META[s].label}</option>
            ))}
          </select>
          <input
            type="text"
            className="control control-grow"
            placeholder="Optional note with the change…"
            aria-label="Note with status change"
            value={statusNote}
            onChange={(e) => setStatusNote(e.target.value)}
            disabled={saving || !nextStatus}
          />
          <button
            type="button"
            className="btn btn-primary"
            disabled={!nextStatus || saving}
            onClick={() =>
              run(async () => {
                await updateStatus(detail.claim_id, nextStatus, statusNote)
                setNextStatus('')
                setStatusNote('')
              })
            }
          >
            {saving ? 'Saving…' : 'Update status'}
          </button>
        </div>
      </div>

      <div className="action-block">
        <label className="action-label" htmlFor="ops-note">Add note</label>
        <div className="action-row">
          <input
            id="ops-note"
            type="text"
            className="control control-grow"
            placeholder="What the next person handling this claim should know…"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            disabled={saving}
          />
          <button
            type="button"
            className="btn btn-secondary"
            disabled={!note.trim() || saving}
            onClick={() =>
              run(async () => {
                await addNote(detail.claim_id, note)
                setNote('')
              })
            }
          >
            {saving ? 'Saving…' : 'Add note'}
          </button>
        </div>
      </div>

      {error ? (
        <p className="action-error" role="alert">{error}</p>
      ) : null}
    </div>
  )
}
