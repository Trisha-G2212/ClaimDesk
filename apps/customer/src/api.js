// The one place that knows where the backend lives.
// Override per app with VITE_API_BASE in .env.local (see .env.example).
const BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000'

/** GET /api/health — used by the shell to prove the backend is reachable. */
export async function apiHealth() {
  const res = await fetch(`${BASE}/api/health`)
  if (!res.ok) throw new Error(`Backend unavailable (HTTP ${res.status})`)
  return res.json()
}
