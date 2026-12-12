/**
 * Level 3: the AI claim-filing workspace.
 *
 * Not a chatbot with a form bolted on: the conversation and the LIVE claim
 * draft sit side by side (stacked on mobile). Every message the customer
 * sends is extracted server-side into the draft via real tools; the form
 * fills as the model works, and the customer can edit any field directly
 * (PATCH — a human action, no model involved). Corrections in conversation
 * update the same fields. Repair costs never appear here — the garage
 * assessment is an operations job.
 */
import { useRef, useState } from 'react'
import { aiConfirm, aiDraft, aiEditDraft, aiFollowUp, aiSubmit } from '../api.js'
import { inr, words } from '../format.js'
import { REQUIRED_DOCS, DOC_LABELS } from '../status.js'
import Icon from './Icon.jsx'
import ErrorNote from './ErrorNote.jsx'

const CLAIM_TYPES = ['accident', 'theft', 'flood', 'glass']
const DOC_TYPES = ['RC', 'DRIVING_LICENCE', 'REPAIR_ESTIMATE', 'PHOTOS', 'FIR', 'BOTH_KEYS']
const MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024

// One-tap starters: the sentence a stressed customer actually types.
const QUICKSTARTS = [
  { label: '🚗 Scratched while parking', text: 'I scraped my car against a wall while parking yesterday evening — the bumper is damaged.' },
  { label: '🧱 Hit in a parking lot', text: 'Another car hit my parked car in a mall parking lot this week.' },
  { label: '🌧️ Flood water damage', text: 'My car was standing in flood water and will not start.' },
  { label: '🔍 Windscreen crack', text: 'The windscreen has a crack from a stone chip on the highway.' },
]

// The claim journey shown after filing — the same stages the ops desk walks.
const JOURNEY = [
  { icon: 'check', label: 'Filed' },
  { icon: 'file', label: 'Documents' },
  { icon: 'car', label: 'Garage assessment' },
  { icon: 'bolt', label: 'Payout estimate' },
  { icon: 'shield', label: 'Decision' },
]

export default function AiAssistant({ onTracked, presetType = '' }) {
  const [thread, setThread] = useState([])
  const [sessionId, setSessionId] = useState(null)
  const [draft, setDraft] = useState(null)
  const [missing, setMissing] = useState([])
  const [estimate, setEstimate] = useState(null)
  const [toolLog, setToolLog] = useState([])
  const [status, setStatus] = useState('idle') // idle | thinking | needs_info | ready | error | filed
  const [confirmed, setConfirmed] = useState(false)
  const [filedClaimId, setFiledClaimId] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const [logOpen, setLogOpen] = useState(false)

  const inputRef = useRef(null)
  const fileRef = useRef(null)
  const [attachment, setAttachment] = useState(null)
  const pendingType = useRef(presetType) // lands in the first message

  function reset() {
    setThread([])
    setSessionId(null)
    setDraft(null)
    setMissing([])
    setEstimate(null)
    setToolLog([])
    setStatus('idle')
    setConfirmed(false)
    setFiledClaimId(null)
    setError(null)
    setAttachment(null)
  }

  function pickAttachment(event) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    if (file.size > MAX_ATTACHMENT_BYTES) {
      setError(new Error('That file is larger than 5 MB — a clear photo works best.'))
      return
    }
    const reader = new FileReader()
    reader.onload = () => setAttachment({ name: file.name, mime: file.type || 'application/pdf', data_b64: String(reader.result).split(',')[1] })
    reader.onerror = () => setError(new Error('We could not read that file. Try again.'))
    reader.readAsDataURL(file)
  }

  async function send(text) {
    const trimmed = (text ?? '').trim()
    if (!trimmed || busy) return
    setBusy(true)
    setError(null)
    let outgoing = trimmed
    if (pendingType.current) {
      outgoing = `${trimmed}\n\n(The kind of claim selected in the app: ${pendingType.current}.)`
      pendingType.current = ''
    }
    setThread((t) => [...t, { role: 'customer', text: trimmed, attachmentName: attachment?.name }])
    setStatus('thinking')
    try {
      const attach = attachment ? [attachment] : []
      const result = sessionId === null
        ? await aiDraft({ description: outgoing, attachments: attach })
        : await aiFollowUp(sessionId, outgoing, attach)
      applyResult(result)
      setThread((t) => [...t, { role: 'ai', text: result.error || result.question || replyLine(result) }])
    } catch (err) {
      setError(err)
      setStatus('error')
    } finally {
      setAttachment(null)
      setBusy(false)
    }
  }

  function replyLine(result) {
    if (result.status === 'ready') return 'Everything is in — review the details and confirm when happy.'
    return 'I have updated your draft. Anything else to add or change?'
  }

  function applyResult(result) {
    setSessionId(result.session_id)
    setDraft(result.draft || {})
    setMissing(result.missing || [])
    setEstimate(result.estimate)
    setToolLog(result.tool_log || [])
    setConfirmed(Boolean(result.confirmed))
    setStatus(result.status || 'needs_info')
  }

  async function editDraft(patch) {
    if (!sessionId) return
    setBusy(true)
    setError(null)
    try {
      applyResult(await aiEditDraft(sessionId, patch))
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  async function confirmAndFile() {
    if (!sessionId || busy) return
    setBusy(true)
    setError(null)
    try {
      await aiConfirm(sessionId)
      const outcome = await aiSubmit(sessionId)
      setFiledClaimId(outcome.claim.claim_id)
      setStatus('filed')
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  if (status === 'filed') {
    return (
      <section className="ai">
        <FiledPanel claimId={filedClaimId} onTrack={() => onTracked(filedClaimId)} onAgain={reset} />
      </section>
    )
  }

  const filledCount = draft ? ['policy_number', 'vehicle_registration', 'claim_type', 'incident_date', 'garage_query', 'description'].filter((f) => draft[f]).length : 0

  return (
    <section className="ai">
      <header className="ai-head">
        <p className="ai-kicker">ClaimDesk AI</p>
        <h1>Tell us what happened. We'll type the form.</h1>
        <p className="ai-lede">
          Describe the incident in your own words — attach a document photo if handy. Watch your claim draft
          fill itself in beside the conversation, edit anything, confirm, done. Repair costs are worked out
          later by our team and your garage — nothing here asks you for figures.
        </p>
      </header>

      <div className="ai-grid">
        {/* --- conversation ------------------------------------------------ */}
        <div className="ai-chat">
          <ol className="ai-thread" aria-live="polite">
            {thread.length === 0 && status !== 'thinking' ? (
              <li className="ai-msg ai-msg-ai">
                <span className="ai-msg-who">ClaimDesk AI</span>
                <p className="ai-msg-text">
                  Hi! Describe what happened to your vehicle — where, when, and which parts got damaged.
                  {presetType ? ` I'll note you picked a ${presetType} claim.` : ''} If you have your policy
                  number handy, include it.
                </p>
                <div className="ai-quickstart">
                  {QUICKSTARTS.map((qs) => (
                    <button
                      key={qs.label}
                      type="button"
                      className="ai-quickstart-chip"
                      onClick={() => {
                        if (inputRef.current) inputRef.current.value = qs.text
                        inputRef.current?.focus()
                      }}
                    >
                      {qs.label}
                    </button>
                  ))}
                </div>
              </li>
            ) : null}
            {thread.map((msg, i) => (
              <li key={i} className={`ai-msg ai-msg-${msg.role}`}>
                <span className="ai-msg-who">{msg.role === 'customer' ? 'You' : 'ClaimDesk AI'}</span>
                <p className="ai-msg-text">
                  {msg.text}
                  {msg.attachmentName ? <span className="ai-msg-attach">📎 {msg.attachmentName}</span> : null}
                </p>
              </li>
            ))}
            {status === 'thinking' ? (
              <li className="ai-msg ai-msg-ai">
                <span className="ai-msg-who">ClaimDesk AI</span>
                <p className="ai-msg-text ai-typing"><span className="ai-dots" /> Working on your claim…</p>
              </li>
            ) : null}
          </ol>

          {error ? <ErrorNote message={error.message} /> : null}

          {toolLog.length > 0 ? (
            <div className="ai-toollog">
              <button type="button" className="ai-toollog-toggle" onClick={() => setLogOpen((v) => !v)}>
                <Icon name="search" size={14} /> {logOpen ? 'Hide' : 'Show'} what the assistant checked ({toolLog.length})
              </button>
              {logOpen ? (
                <ul>
                  {toolLog.map((entry, i) => (
                    <li key={i}>
                      <span className={`ai-tool-ok ${entry.ok ? 'is-ok' : 'is-no'}`}>{entry.ok ? '✓' : '✗'}</span>
                      <span className="mono">{entry.tool}</span>
                      <span className="ai-tool-summary">{entry.summary || (entry.ok ? 'done' : 'blocked')}</span>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          ) : null}

          <form
            className="ai-composer"
            onSubmit={(e) => {
              e.preventDefault()
              const text = inputRef.current.value
              inputRef.current.value = ''
              send(text)
            }}
          >
            <textarea
              ref={inputRef}
              className="ai-input"
              rows={3}
              placeholder="e.g. Yesterday evening someone scraped my rear bumper in the mall parking lot…"
              aria-label="Describe what happened"
              disabled={busy}
            />
            <div className="ai-composer-row">
              <input ref={fileRef} type="file" accept="image/*,application/pdf" hidden onChange={pickAttachment} />
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => fileRef.current?.click()} disabled={busy}>
                📎 {attachment ? attachment.name : 'Attach document'}
              </button>
              <button type="submit" className="btn btn-primary" disabled={busy}>
                {sessionId === null ? 'Start my claim' : 'Send'} <Icon name="arrow" size={15} />
              </button>
            </div>
          </form>
        </div>

        {/* --- the live draft ---------------------------------------------- */}
        <aside className="ai-side" aria-label="Your claim draft">
          {draft ? (
            <DraftCard
              draft={draft}
              missing={missing}
              estimate={estimate}
              confirmed={confirmed}
              busy={busy}
              filledCount={filledCount}
              onEdit={editDraft}
              onConfirm={confirmAndFile}
            />
          ) : (
            <div className="ai-draft ai-draft-empty">
              <Icon name="file" size={26} />
              <p className="ai-draft-empty-title">Your claim draft appears here</p>
              <p className="ai-draft-empty-sub">
                As you describe the incident, each field fills in from what you actually said. Nothing is
                invented, and you confirm before anything is filed.
              </p>
            </div>
          )}
        </aside>
      </div>
    </section>
  )
}

/** The structured, editable draft: live progress, per-field edits land as
 * PATCH calls (human action), damaged-part chips, document checklist, the
 * engine's provisional estimate and the honest missing list. */
function DraftCard({ draft, missing, estimate, confirmed, busy, filledCount, onEdit, onConfirm }) {
  const [type, setType] = useState(draft.claim_type || '')
  const [garage, setGarage] = useState(draft.garage_query || '')
  const [newPart, setNewPart] = useState('')
  const docs = draft.documents || []
  const parts = draft.damaged_parts || []
  const requiredDocs = draft.claim_type ? REQUIRED_DOCS[draft.claim_type] || [] : []

  function toggleDoc(doc) {
    const next = docs.includes(doc) ? docs.filter((d) => d !== doc) : [...docs, doc]
    onEdit({ documents: next })
  }

  function addPart() {
    const part = newPart.trim()
    if (!part || parts.includes(part)) {
      setNewPart('')
      return
    }
    onEdit({ damaged_parts: [...parts, part].slice(0, 12) })
    setNewPart('')
  }

  const pct = Math.round((filledCount / 6) * 100)

  return (
    <div className="ai-draft">
      <div className="ai-draft-head">
        <h2>Live draft</h2>
        <span className={`ai-draft-state ${missing.length === 0 ? 'is-ready' : 'is-pending'}`}>
          {missing.length === 0 ? (confirmed ? 'Confirmed' : 'Ready to file') : `${filledCount}/6 filled`}
        </span>
      </div>
      <div className="ai-progress" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
        <span style={{ width: `${pct}%` }} />
      </div>

      <div className="ai-draft-grid">
        <label className="ai-field">
          <span>Policy number {draft.policy_number ? '✓' : ''}</span>
          <input className="control" value={draft.policy_number || ''} readOnly placeholder="Tell the assistant" />
        </label>
        <label className="ai-field">
          <span>Registration {draft.vehicle_registration ? '✓' : ''}</span>
          <input className="control" value={draft.vehicle_registration || ''} readOnly placeholder="Tell the assistant" />
        </label>
        <label className="ai-field">
          <span>Claim type {draft.claim_type ? '✓' : ''}</span>
          <select className="control" value={draft.claim_type || ''} onChange={(e) => { setType(e.target.value); onEdit({ claim_type: e.target.value }) }}>
            <option value="">Choose…</option>
            {CLAIM_TYPES.map((t) => (
              <option key={t} value={t}>{words(t)}</option>
            ))}
          </select>
        </label>
        <label className="ai-field">
          <span>Incident date {draft.incident_date ? '✓' : ''}</span>
          <input className="control" type="date" value={draft.incident_date || ''} onChange={(e) => onEdit({ incident_date: e.target.value })} />
        </label>
        <label className="ai-field ai-field-wide">
          <span>Garage {draft.garage_name ? '✓' : ''}</span>
          <input
            className="control"
            value={garage}
            onChange={(e) => setGarage(e.target.value)}
            onBlur={() => garage !== (draft.garage_query || '') && onEdit({ garage_query: garage })}
            placeholder="Name as you know it — e.g. Sharma Motors Works"
          />
          {draft.garage_name && !draft.garage_name.toLowerCase().includes(garage.toLowerCase()) ? (
            <span className="ai-field-note">Matched: {draft.garage_name}</span>
          ) : null}
        </label>
        <label className="ai-field ai-field-wide">
          <span>What happened {draft.description ? '✓' : ''}</span>
          <textarea
            className="control"
            rows={3}
            defaultValue={draft.description || ''}
            key={draft.description}
            onBlur={(e) => e.target.value.trim() && e.target.value !== draft.description && onEdit({ description: e.target.value })}
          />
        </label>
      </div>

      <div className="ai-subblock">
        <p className="ai-field-label">Damaged components {parts.length ? `(${parts.length})` : ''}</p>
        <div className="ai-docs">
          {parts.map((part) => (
            <span key={part} className="ai-doc-chip is-held">
              {part}
              <button type="button" className="ai-chip-x" aria-label={`Remove ${part}`} onClick={() => onEdit({ damaged_parts: parts.filter((p) => p !== part) })}>✕</button>
            </span>
          ))}
          <input
            className="ai-part-input"
            placeholder="Add a part…"
            value={newPart}
            onChange={(e) => setNewPart(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), addPart())}
            onBlur={addPart}
          />
        </div>
      </div>

      <div className="ai-subblock">
        <p className="ai-field-label">Documents {requiredDocs.length ? <span className="ai-field-note">needed for a {words(draft.claim_type)} claim: {requiredDocs.map((d) => DOC_LABELS[d] || d).join(', ')}</span> : null}</p>
        <div className="ai-docs">
          {DOC_TYPES.map((doc) => (
            <button key={doc} type="button" className={`ai-doc-chip ${docs.includes(doc) ? 'is-held' : ''}`} onClick={() => toggleDoc(doc)}>
              {docs.includes(doc) ? '✓ ' : ''}{DOC_LABELS[doc] || words(doc)}
            </button>
          ))}
        </div>
      </div>

      {estimate ? <EstimateCard estimate={estimate} /> : null}

      {missing.length > 0 ? (
        <div className="ai-missing">
          <p className="ai-missing-title">Still needed from you</p>
          <ul>
            {missing.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {missing.length === 0 && !confirmed ? (
        <button type="button" className="btn btn-primary ai-confirm" onClick={onConfirm} disabled={busy}>
          {busy ? 'Filing…' : 'Confirm & file this claim'}
        </button>
      ) : null}
      {confirmed ? <p className="ai-confirmed-note">Confirmed — filing…</p> : null}
    </div>
  )
}

/** The engine's provisional numbers — real output, clearly labelled
 * provisional; final money waits for the garage assessment. */
function EstimateCard({ estimate }) {
  return (
    <div className="ai-estimate">
      <p className="ai-estimate-title">
        Provisional rules-engine estimate <span className="mono">{estimate.matched_rule}</span>
      </p>
      <p className="ai-estimate-line">
        {estimate.estimated_payable_inr != null
          ? `Estimated payable ${inr(estimate.estimated_payable_inr)} — before the garage's assessment.`
          : 'The engine needs a bit more to estimate (documents, garage).'}
        {estimate.ncb_at_stake_inr > 0 ? ` NCB at stake: ${inr(estimate.ncb_at_stake_inr)}.` : ''}
      </p>
      {estimate.missing_documents?.length ? (
        <p className="ai-estimate-missing">Still needed: {estimate.missing_documents.map(words).join(', ')}.</p>
      ) : null}
      <p className="ai-estimate-note">Final figures are set by our team from the garage's itemised assessment.</p>
    </div>
  )
}

function FiledPanel({ claimId, onTrack, onAgain }) {
  return (
    <div className="ai-filed" role="status">
      <Icon name="check" size={22} />
      <div>
        <p className="ai-filed-title">Claim filed — tracking ID <span className="mono">{claimId}</span></p>
        <p className="ai-filed-sub">Here's what happens next. We keep this page updated at every step.</p>
        <ol className="ai-journey">
          {JOURNEY.map((step, index) => (
            <li key={step.label} className={index === 0 ? 'is-done' : ''}>
              <span className="j-dot"><Icon name={step.icon} size={14} /></span>
              <span>{step.label}</span>
            </li>
          ))}
        </ol>
        <div className="ai-filed-actions">
          <button type="button" className="btn btn-primary" onClick={onTrack}>Track this claim</button>
          <button type="button" className="btn btn-ghost" onClick={onAgain}>File another</button>
        </div>
      </div>
    </div>
  )
}
