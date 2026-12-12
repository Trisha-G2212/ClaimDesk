/**
 * Level 3: the AI claim-filing assistant.
 *
 * A conversation with the backend agent: the customer describes what
 * happened in their own words (optionally attaching a document for the
 * model to read); the agent returns a structured draft, what's still
 * missing, a rules-engine estimate and a visible log of every tool call.
 *
 * Human control is kept in the UI exactly as the backend enforces it:
 * the draft card is editable (PATCH, no model involved), confirm is a
 * distinct button, and submission only exists after confirm. Repair
 * costs are deliberately absent — operations assesses them later.
 */
import { useRef, useState } from 'react'
import { aiConfirm, aiDraft, aiEditDraft, aiFollowUp, aiSubmit } from '../api.js'
import { inr, words } from '../format.js'
import Icon from './Icon.jsx'
import ErrorNote from './ErrorNote.jsx'

const CLAIM_TYPES = ['accident', 'theft', 'flood', 'glass']
const DOC_TYPES = ['RC', 'DRIVING_LICENCE', 'REPAIR_ESTIMATE', 'PHOTOS', 'FIR', 'BOTH_KEYS']
const MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024

export default function AiAssistant({ onTracked }) {
  const [thread, setThread] = useState([]) // {role:'customer'|'ai', text}
  const [sessionId, setSessionId] = useState(null)
  const [draft, setDraft] = useState(null)
  const [missing, setMissing] = useState([])
  const [estimate, setEstimate] = useState(null)
  const [question, setQuestion] = useState(null)
  const [toolLog, setToolLog] = useState([])
  const [status, setStatus] = useState('idle') // idle | thinking | needs_info | ready | error | filed
  const [confirmed, setConfirmed] = useState(false)
  const [filedClaimId, setFiledClaimId] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  const inputRef = useRef(null)
  const fileRef = useRef(null)
  const [attachment, setAttachment] = useState(null)
  const [logOpen, setLogOpen] = useState(false)

  function reset() {
    setThread([])
    setSessionId(null)
    setDraft(null)
    setMissing([])
    setEstimate(null)
    setQuestion(null)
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
      setError(new Error('That file is larger than 5 MB — a photo of the document works best.'))
      return
    }
    const reader = new FileReader()
    reader.onload = () =>
      setAttachment({ name: file.name, mime: file.type || 'application/pdf', data_b64: String(reader.result).split(',')[1] })
    reader.onerror = () => setError(new Error('We could not read that file. Try again.'))
    reader.readAsDataURL(file)
  }

  async function send(text, first) {
    const trimmed = text.trim()
    if (!trimmed || busy) return
    setBusy(true)
    setError(null)
    setThread((t) => [...t, { role: 'customer', text: trimmed, attachmentName: attachment?.name }])
    setStatus('thinking')
    try {
      const payload = first
        ? { description: trimmed, attachments: attachment ? [attachment] : [] }
        : { session_id: sessionId, message: trimmed, attachments: attachment ? [attachment] : [] }
      const result = first ? await aiDraft(payload) : await aiFollowUp(sessionId, trimmed, attachment ? [attachment] : [])
      applyResult(result)
      setThread((t) => [...t, { role: 'ai', text: result.question || result.error || replyLine(result) }])
    } catch (err) {
      setError(err)
      setStatus('error')
    } finally {
      setAttachment(null)
      setBusy(false)
    }
  }

  function replyLine(result) {
    if (result.status === 'ready') return 'I have everything I need — review the details below and confirm.'
    if (result.error) return result.error
    return 'Here is what I have so far — anything to add?'
  }

  function applyResult(result) {
    setSessionId(result.session_id)
    setDraft(result.draft || {})
    setMissing(result.missing || [])
    setEstimate(result.estimate)
    setQuestion(result.question)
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

  return (
    <section className="ai">
      <header className="ai-head">
        <p className="ai-kicker">ClaimDesk AI</p>
        <h1>Tell us what happened. We'll type the form.</h1>
        <p className="ai-lede">
          Describe the incident in your own words — attach a document photo if handy. Repair costs are worked out
          later by our team and the garage; nothing here asks you for figures.
        </p>
      </header>

      {status === 'filed' ? (
        <div className="ai-filed" role="status">
          <Icon name="check" size={20} />
          <div>
            <p className="ai-filed-title">Claim filed — tracking ID <span className="mono">{filedClaimId}</span></p>
            <p className="ai-filed-sub">Follow it any time; we update the timeline at every step.</p>
            <div className="ai-filed-actions">
              <button type="button" className="btn btn-primary" onClick={() => onTracked(filedClaimId)}>
                Track this claim
              </button>
              <button type="button" className="btn btn-ghost" onClick={reset}>
                File another
              </button>
            </div>
          </div>
        </div>
      ) : (
        <>
          <ol className="ai-thread" aria-live="polite">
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
                <p className="ai-msg-text ai-typing">Reading what you wrote…</p>
              </li>
            ) : null}
          </ol>

          {error ? <ErrorNote message={error.message} /> : null}

          {draft ? <DraftCard draft={draft} missing={missing} estimate={estimate} confirmed={confirmed} busy={busy} onEdit={editDraft} onConfirm={confirmAndFile} /> : null}

          {toolLog.length > 0 ? (
            <div className="ai-toollog">
              <button type="button" className="ai-toollog-toggle" onClick={() => setLogOpen((v) => !v)}>
                <Icon name="search" size={14} /> {logOpen ? 'Hide' : 'Show'} what the assistant checked ({toolLog.length} step{toolLog.length === 1 ? '' : 's'})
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
              send(text, sessionId === null)
            }}
          >
            <textarea
              ref={inputRef}
              className="ai-input"
              rows={3}
              placeholder={
                sessionId === null
                  ? 'e.g. Yesterday evening someone scraped my bumper in the mall parking lot…'
                  : 'Answer the assistant…'
              }
              aria-label="Describe what happened"
              disabled={busy}
            />
            <div className="ai-composer-row">
              <input ref={fileRef} type="file" accept="image/*,application/pdf" hidden onChange={pickAttachment} />
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => fileRef.current?.click()} disabled={busy}>
                📎 {attachment ? attachment.name : 'Attach document'}
              </button>
              <button type="submit" className="btn btn-primary" disabled={busy}>
                {sessionId === null ? 'Start my claim' : 'Send'}
              </button>
            </div>
          </form>
        </>
      )}
    </section>
  )
}

/** The structured draft: editable fields (human edits, no model), the
 * engine's estimate and the honest missing list. */
function DraftCard({ draft, missing, estimate, confirmed, busy, onEdit, onConfirm }) {
  const [desc, setDesc] = useState(draft.description || '')
  const [type, setType] = useState(draft.claim_type || '')
  const [date, setDate] = useState(draft.incident_date || '')
  const [garage, setGarage] = useState(draft.garage_query || '')
  const [docs, setDocs] = useState(draft.documents || [])

  function toggleDoc(doc) {
    const next = docs.includes(doc) ? docs.filter((d) => d !== doc) : [...docs, doc]
    setDocs(next)
    onEdit({ documents: next })
  }

  return (
    <div className="ai-draft">
      <div className="ai-draft-head">
        <h2>Your claim draft</h2>
        <span className={`ai-draft-state ${missing.length === 0 ? 'is-ready' : 'is-pending'}`}>
          {missing.length === 0 ? (confirmed ? 'Confirmed' : 'Ready to file') : 'Needs a little more'}
        </span>
      </div>

      <div className="ai-draft-grid">
        <label className="ai-field">
          <span>Policy number</span>
          <input className="control" value={draft.policy_number || ''} readOnly placeholder="Tell the assistant your policy number" />
        </label>
        <label className="ai-field">
          <span>Vehicle registration</span>
          <input className="control" value={draft.vehicle_registration || ''} readOnly placeholder="Tell the assistant your registration" />
        </label>
        <label className="ai-field">
          <span>What kind of claim</span>
          <select
            className="control"
            value={type}
            onChange={(e) => {
              setType(e.target.value)
              onEdit({ claim_type: e.target.value })
            }}
          >
            <option value="">Choose…</option>
            {CLAIM_TYPES.map((t) => (
              <option key={t} value={t}>{words(t)}</option>
            ))}
          </select>
        </label>
        <label className="ai-field">
          <span>Date of incident</span>
          <input
            className="control"
            type="date"
            value={date}
            onChange={(e) => {
              setDate(e.target.value)
              onEdit({ incident_date: e.target.value })
            }}
          />
        </label>
        <label className="ai-field ai-field-wide">
          <span>Garage (name as you know it)</span>
          <input
            className="control"
            value={garage}
            onChange={(e) => setGarage(e.target.value)}
            onBlur={() => garage !== (draft.garage_query || '') && onEdit({ garage_query: garage })}
            placeholder="e.g. Sharma Motors Works"
          />
        </label>
        <label className="ai-field ai-field-wide ai-field-area">
          <span>What happened</span>
          <textarea
            className="control"
            rows={3}
            value={desc}
            onChange={(e) => setDesc(e.target.value)}
            onBlur={() => desc.trim() && desc !== draft.description && onEdit({ description: desc })}
          />
        </label>
      </div>

      <p className="ai-field-label">Documents you already have</p>
      <div className="ai-docs">
        {DOC_TYPES.map((doc) => (
          <button key={doc} type="button" className={`ai-doc-chip ${docs.includes(doc) ? 'is-held' : ''}`} onClick={() => toggleDoc(doc)}>
            {docs.includes(doc) ? '✓ ' : ''}{words(doc)}
          </button>
        ))}
      </div>

      {estimate ? (
        <div className="ai-estimate">
          <p className="ai-estimate-title">
            Rules-engine estimate <span className="mono">{estimate.matched_rule}</span>
          </p>
          <p className="ai-estimate-line">
            {estimate.status === 'DOCS_PENDING' || missing.length > 0
              ? 'A provisional run — final numbers depend on the garage estimate and remaining documents.'
              : `Estimated payable ${inr(estimate.estimated_payable_inr)}.`}
            {estimate.ncb_at_stake_inr > 0 ? ` NCB at stake: ${inr(estimate.ncb_at_stake_inr)}.` : ''}
          </p>
          {estimate.missing_documents?.length ? (
            <p className="ai-estimate-missing">Still needed: {estimate.missing_documents.map(words).join(', ')}.</p>
          ) : null}
          <p className="ai-estimate-note">Repair costs are assessed by our team with your garage — you never quote figures.</p>
        </div>
      ) : null}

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
          {busy ? 'Filing…' : 'Review ✓ — file this claim'}
        </button>
      ) : null}
      {confirmed ? <p className="ai-confirmed-note">Confirmed — filing…</p> : null}
    </div>
  )
}
