/**
 * Level 3: "Ask ClaimDesk AI" — the ops knowledge assistant.
 *
 * Strictly read-only, and the panel says so: answers are grounded in tool
 * results (claim detail with the stored engine decision, queue search, rule
 * books, SLA clock, desk aggregates) and every tool call is shown as a chip
 * next to the answer, so a handler can always see what the assistant
 * actually looked up. No write affordance exists anywhere in this panel.
 *
 * Context-aware: opened while a claim is on screen, the conversation starts
 * anchored to that claim and the suggestions are about it. Follow-up
 * questions keep the session, so "and what about the deductible?" still
 * refers to the same claim.
 */
import { useEffect, useRef, useState } from 'react'
import { opsAsk } from '../api.js'
import { inr, words } from '../format.js'
import Icon from './Icon.jsx'

const GENERAL_SUGGESTIONS = [
  'Which claims are closest to breaching SLA?',
  'What does the M-4 depreciation table say for plastic parts?',
  'What documents does a theft claim need?',
  'How much estimated payout is on the desk?',
]

export default function OpsAssistant({ claim = null }) {
  const [open, setOpen] = useState(false)
  const [thread, setThread] = useState([]) // {question, answer, error, tools}
  const [sessionId, setSessionId] = useState(null)
  const [anchoredClaim, setAnchoredClaim] = useState(null)
  const [busy, setBusy] = useState(false)
  const [input, setInput] = useState('')
  const listEndRef = useRef(null)
  const seenClaimRef = useRef(null)

  useEffect(() => {
    if (open) listEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [thread, open, busy])

  // A new claim on screen starts a fresh, anchored conversation: reuse would
  // silently mix two claims' contexts — worse than a shorter memory.
  useEffect(() => {
    if (!claim || claim.claim_id === seenClaimRef.current) return
    seenClaimRef.current = claim.claim_id
    setSessionId(null)
    setThread([])
    setAnchoredClaim(claim)
  }, [claim])

  const claimId = claim?.claim_id || anchoredClaim?.claim_id || null

  const claimSuggestions = claim
    ? [
        `Why is ${claim.claim_id} in its current status?`,
        claim.flags?.matched_rule
          ? `Explain the ${claim.flags.matched_rule} decision on ${claim.claim_id}`
          : `What flags does ${claim.claim_id} carry?`,
        claim.estimated_payable_inr != null
          ? `How was the ${inr(claim.estimated_payable_inr)} payout for ${claim.claim_id} calculated?`
          : `What payout will ${claim.claim_id} get once the garage quotes?`,
        `What documents is ${claim.claim_id} still missing?`,
      ]
    : []

  async function ask(text) {
    const question = (text ?? input).trim()
    if (!question || busy) return
    setInput('')
    setBusy(true)
    setThread((t) => [...t, { question, answer: null, error: null, tools: [] }])
    try {
      const result = await opsAsk(question, sessionId, claimId)
      setSessionId(result.session_id)
      setThread((t) => {
        const next = [...t]
        next[next.length - 1] = {
          question,
          answer: result.answer,
          error: result.error,
          tools: result.tool_log || [],
        }
        return next
      })
    } catch (err) {
      setThread((t) => {
        const next = [...t]
        next[next.length - 1] = { question, answer: null, error: err.message, tools: [] }
        return next
      })
    } finally {
      setBusy(false)
    }
  }

  const suggestions = thread.length === 0 ? (claim ? claimSuggestions : GENERAL_SUGGESTIONS) : []

  return (
    <>
      <button
        type="button"
        className={`aiops-fab ${open ? 'is-open' : ''}`}
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        title="Ask ClaimDesk AI"
      >
        <Icon name="star" size={18} />
        <span>Ask AI</span>
      </button>

      {open ? (
        <aside className="aiops" aria-label="Ask ClaimDesk AI">
          <header className="aiops-head">
            <div>
              <p className="aiops-title">ClaimDesk AI</p>
              <p className="aiops-sub">
                {claimId
                  ? `Context: ${claimId} · read-only · cites the rules engine`
                  : 'Read-only · grounded in your claims data · cites the rules engine'}
              </p>
            </div>
            <button type="button" className="aiops-close" onClick={() => setOpen(false)} aria-label="Close">
              ✕
            </button>
          </header>

          <div className="aiops-thread">
            {thread.length === 0 ? (
              <div className="aiops-empty">
                <p>
                  {claimId
                    ? `Ask about this claim — its status, payout maths, missing documents or the rule behind the decision.`
                    : 'Ask about claims, documents, SLA clocks or the policy rules.'}
                </p>
                {suggestions.map((s) => (
                  <button key={s} type="button" className="aiops-suggestion" onClick={() => ask(s)} disabled={busy}>
                    {s}
                  </button>
                ))}
              </div>
            ) : null}
            {thread.map((turn, i) => (
              <div key={i} className="aiops-turn">
                <p className="aiops-question">{turn.question}</p>
                {turn.answer ? <p className="aiops-answer">{turn.answer}</p> : null}
                {turn.error ? <p className="aiops-error" role="alert">{turn.error}</p> : null}
                {turn.tools?.length ? (
                  <p className="aiops-tools">
                    {turn.tools.map((tool, j) => (
                      <span key={j} className={`aiops-tool ${tool.ok ? 'is-ok' : 'is-no'}`} title={tool.summary}>
                        {tool.ok ? '✓' : '✗'} <span className="mono">{tool.tool}</span>
                      </span>
                    ))}
                  </p>
                ) : null}
              </div>
            ))}
            {busy ? <p className="aiops-typing">Checking the desk…</p> : null}
            <div ref={listEndRef} />
          </div>

          <form
            className="aiops-composer"
            onSubmit={(e) => {
              e.preventDefault()
              ask()
            }}
          >
            <input
              className="control aiops-input"
              placeholder={claimId ? `Ask about ${claimId}…` : 'Ask about a claim, a rule, the SLA clock…'}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={busy}
            />
            <button type="submit" className="btn btn-primary" disabled={busy || !input.trim()}>
              Ask
            </button>
          </form>
        </aside>
      ) : null}
    </>
  )
}
