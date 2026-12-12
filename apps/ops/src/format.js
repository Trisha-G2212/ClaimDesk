// Display formatting shared by the ops desk (and later the customer app).
const inrFormatter = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 0,
})

/** ₹1,23,456 — Indian grouping, whole rupees (rules round to the rupee). */
export function inr(amount) {
  return inrFormatter.format(amount)
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** "2026-12-06" -> "6 Dec 2026" */
export function date(isoDate) {
  if (!isoDate) return '—'
  const [y, m, d] = isoDate.split('-').map(Number)
  return `${d} ${MONTHS[m - 1]} ${y}`
}

/** "2026-12-06T10:40:00" -> "6 Dec, 10:40" */
export function datetime(iso) {
  if (!iso) return '—'
  const [datePart, timePart] = iso.split('T')
  const [y, m, d] = datePart.split('-').map(Number)
  const hhmm = (timePart || '').slice(0, 5)
  return `${d} ${MONTHS[m - 1]} ${y}${hhmm ? `, ${hhmm}` : ''}`
}

/** Human label for a SCREAMING_SNAKE token. */
export function words(token) {
  return String(token || '')
    .toLowerCase()
    .replaceAll('_', ' ')
}
