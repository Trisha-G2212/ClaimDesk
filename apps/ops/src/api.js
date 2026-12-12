// The one place that knows where the backend lives (override: VITE_API_BASE).
const BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000'

export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

async function request(path, options = {}) {
  let res
  try {
    res = await fetch(`${BASE}${path}`, {
      headers: { 'Content-Type': 'application/json' },
      ...options,
    })
  } catch {
    throw new ApiError(0, 'Cannot reach the ClaimDesk backend. Is it running on port 8000?')
  }
  if (!res.ok) {
    let message = `Request failed (HTTP ${res.status})`
    try {
      const body = await res.json()
      if (Array.isArray(body.detail)) message = body.detail.map((d) => d.msg).join('; ')
      else if (body.detail) message = body.detail
    } catch {
      /* keep default message */
    }
    throw new ApiError(res.status, message)
  }
  return res.json()
}

export const fetchHealth = () => request('/api/health')

/** Command-centre aggregates (Stage 11): rendered as-is, never recomputed. */
export const fetchSummary = () => request('/api/summary')

export function fetchClaims(params) {
  const clean = Object.fromEntries(
    Object.entries(params || {}).filter(([, v]) => v !== '' && v != null),
  )
  return request(`/api/claims?${new URLSearchParams(clean)}`)
}

export const fetchClaim = (claimId) => request(`/api/claims/${encodeURIComponent(claimId)}`)

export function updateStatus(claimId, status, note) {
  return request(`/api/claims/${encodeURIComponent(claimId)}/status`, {
    method: 'PATCH',
    body: JSON.stringify({ status, note: note || null }),
  })
}

export function addNote(claimId, note) {
  return request(`/api/claims/${encodeURIComponent(claimId)}/notes`, {
    method: 'POST',
    body: JSON.stringify({ note }),
  })
}

/** Ops repair assessment (Level 3): replace the itemised estimate; the
 * backend re-runs the deterministic engine and returns the fresh claim.
 * source records how the estimate arrived (garage_manual, garage_email…). */
export function updateEstimate(claimId, lines, note, source = 'garage_manual') {
  return request(`/api/claims/${encodeURIComponent(claimId)}/estimate`, {
    method: 'PATCH',
    body: JSON.stringify({ lines, note: note || null, source }),
  })
}

/** Ask ClaimDesk AI (ops knowledge assistant). Read-only, grounded, tool
 * log included. Pass sessionId to continue a conversation and claimId to
 * anchor the conversation on the claim the handler is viewing. */
export function opsAsk(question, sessionId, claimId) {
  return request('/api/agent/ops/ask', {
    method: 'POST',
    body: JSON.stringify({
      question,
      session_id: sessionId || null,
      claim_id: claimId || null,
    }),
  })
}
