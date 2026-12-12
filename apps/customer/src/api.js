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
    throw new ApiError(0, "We can't reach ClaimDesk right now. Please check your connection and try again.")
  }
  if (!res.ok) {
    let message = `Something went wrong (HTTP ${res.status})`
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

export const verifyPolicy = (policyNumber, vehicleRegistration) =>
  request('/api/policies/verify', {
    method: 'POST',
    body: JSON.stringify({ policy_number: policyNumber, vehicle_registration: vehicleRegistration }),
  })

export const fetchGarages = () => request('/api/garages')

export const createClaim = (payload) =>
  request('/api/claims', { method: 'POST', body: JSON.stringify(payload) })

export const fetchClaim = (claimId) => request(`/api/claims/${encodeURIComponent(claimId)}`)

/** The customer's answer to the NCB advisory (R6): PROCEED continues the
 * claim, WITHDRAW closes it with the no-claim bonus preserved. */
export const submitNcbDecision = (claimId, decision) =>
  request(`/api/claims/${encodeURIComponent(claimId)}/ncb-decision`, {
    method: 'POST',
    body: JSON.stringify({ decision }),
  })

export function fetchClaims(params) {
  const clean = Object.fromEntries(
    Object.entries(params || {}).filter(([, v]) => v !== '' && v != null),
  )
  return request(`/api/claims?${new URLSearchParams(clean)}`)
}

// --- Level 3: the AI claim-filing assistant -------------------------------------

export const aiDraft = (payload) => request('/api/agent/draft', { method: 'POST', body: JSON.stringify(payload) })

export const aiFollowUp = (sessionId, message, attachments = []) =>
  request(`/api/agent/draft/${encodeURIComponent(sessionId)}/message`, {
    method: 'POST',
    body: JSON.stringify({ session_id: sessionId, message, attachments }),
  })

export const aiEditDraft = (sessionId, patch) =>
  request(`/api/agent/draft/${encodeURIComponent(sessionId)}`, {
    method: 'PATCH',
    body: JSON.stringify(patch),
  })

export const aiConfirm = (sessionId) =>
  request('/api/agent/confirm', { method: 'POST', body: JSON.stringify({ session_id: sessionId }) })

export const aiSubmit = (sessionId) =>
  request('/api/agent/submit', { method: 'POST', body: JSON.stringify({ session_id: sessionId }) })
