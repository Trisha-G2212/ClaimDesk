// Status vocabulary and presentation. The strings are the rule-named statuses
// from 02-rules (B3/B4/B5) plus SUBMITTED; see server/app/domain.py.
export const STATUS_ORDER = [
  'SUBMITTED',
  'DOCS_PENDING',
  'MANUAL_REVIEW',
  'SENIOR_REVIEW',
  'CUSTOMER_CONFIRMATION_PENDING',
  'FAST_TRACK_APPROVED',
  'APPROVED',
  'SETTLED',
  'REJECT_RECOMMENDED',
  'REJECTED',
  'AUTO_CLOSED',
]

export const STATUS_META = {
  SUBMITTED: { label: 'Submitted', tone: 'neutral' },
  DOCS_PENDING: { label: 'Docs pending', tone: 'amber' },
  MANUAL_REVIEW: { label: 'Manual review', tone: 'ink' },
  SENIOR_REVIEW: { label: 'Senior review', tone: 'deep' },
  CUSTOMER_CONFIRMATION_PENDING: { label: 'Awaiting customer', tone: 'amber' },
  FAST_TRACK_APPROVED: { label: 'Fast-tracked', tone: 'good' },
  APPROVED: { label: 'Approved', tone: 'good' },
  SETTLED: { label: 'Settled', tone: 'done' },
  REJECT_RECOMMENDED: { label: 'Reject recommended', tone: 'bad' },
  REJECTED: { label: 'Rejected', tone: 'bad' },
  AUTO_CLOSED: { label: 'Auto-closed', tone: 'faded' },
}

export const CLAIM_TYPES = ['accident', 'theft', 'flood', 'glass']

// Statuses a human must act on (B3): the queue accents these and the detail
// desk opens with a review banner. Data the rules define, not a UI invention.
export const REVIEW_STATUSES = [
  'MANUAL_REVIEW',
  'SENIOR_REVIEW',
  'CUSTOMER_CONFIRMATION_PENDING',
  'REJECT_RECOMMENDED',
]
