// Customer-facing status copy. The status strings come from the backend
// (rule-named statuses); the words here translate them for the customer.
export const STATUS_GUIDE = {
  SUBMITTED: {
    label: 'Claim received',
    tone: 'neutral',
    doing: "We've received your claim and it's in our system.",
    needed: 'Nothing from you right now.',
    next: 'Our team checks the details and tells you if anything is missing.',
  },
  DOCS_PENDING: {
    label: 'Documents needed',
    tone: 'amber',
    doing: "We're checking the documents for your claim.",
    needed: 'Please share the missing documents listed below.',
    next: 'As soon as everything is in, your review starts.',
  },
  MANUAL_REVIEW: {
    label: 'Under review',
    tone: 'ink',
    doing: 'A claims officer is reviewing your case.',
    needed: 'Nothing from you right now.',
    next: "We'll update you the moment review completes.",
  },
  SENIOR_REVIEW: {
    label: 'Final review',
    tone: 'deep',
    doing: 'A senior claims officer is personally reviewing your case.',
    needed: 'Nothing from you right now.',
    next: 'This step exists for larger or special claims — we stay on it.',
  },
  CUSTOMER_CONFIRMATION_PENDING: {
    label: 'Your confirmation needed',
    tone: 'amber',
    doing: 'We have a question about how you’d like to proceed.',
    needed: 'Please confirm with our team so we can move ahead.',
    next: 'Once you decide, we complete your claim accordingly.',
  },
  FAST_TRACK_APPROVED: {
    label: 'Approved — fast track',
    tone: 'good',
    doing: 'Good news: your claim is approved.',
    needed: 'Nothing from you right now.',
    next: 'We coordinate with the garage for the repair.',
  },
  APPROVED: {
    label: 'Approved',
    tone: 'good',
    doing: 'Your claim is approved.',
    needed: 'Nothing from you right now.',
    next: 'Payment or repair goes ahead from here.',
  },
  SETTLED: {
    label: 'Settled',
    tone: 'done',
    doing: 'This claim is fully settled.',
    needed: 'Nothing — you’re all done.',
    next: 'No further action is needed.',
  },
  REJECT_RECOMMENDED: {
    label: 'Final checks',
    tone: 'ink',
    doing: 'Your claim is in its final checks.',
    needed: 'Nothing from you right now.',
    next: 'A senior team member personally confirms the outcome before we tell you anything.',
  },
  REJECTED: {
    label: 'Claim closed',
    tone: 'bad',
    doing: 'This claim has been closed.',
    needed: 'If anything is unclear, contact our team.',
    next: 'We can walk you through the decision and your options.',
  },
  AUTO_CLOSED: {
    label: 'Closed',
    tone: 'faded',
    doing: 'This claim was closed because documents didn’t arrive in time.',
    needed: 'If you still want to claim, contact us — we can reopen the process.',
    next: 'We’re here to help you restart if needed.',
  },
}

// B1: documents required per claim type (transcribed from 02-rules).
export const REQUIRED_DOCS = {
  accident: ['RC', 'DRIVING_LICENCE', 'REPAIR_ESTIMATE', 'PHOTOS'],
  theft: ['RC', 'DRIVING_LICENCE', 'FIR', 'BOTH_KEYS'],
  flood: ['RC', 'PHOTOS', 'REPAIR_ESTIMATE'],
  glass: ['RC', 'PHOTOS', 'REPAIR_ESTIMATE'],
}

export const DOC_LABELS = {
  RC: 'Registration certificate (RC)',
  DRIVING_LICENCE: 'Driving licence',
  REPAIR_ESTIMATE: 'Repair estimate',
  PHOTOS: 'Photos of the damage',
  FIR: 'FIR copy (police report)',
  BOTH_KEYS: 'Both car keys',
}

export const CLAIM_TYPES = [
  { value: 'accident', title: 'Accident', hint: 'A collision or impact, big or small' },
  { value: 'theft', title: 'Theft', hint: 'The car was stolen' },
  { value: 'flood', title: 'Flood', hint: 'Water damage from flooding or storms' },
  { value: 'glass', title: 'Glass', hint: 'Windshield or window glass damage' },
]

export const PART_TYPES = ['plastic', 'rubber', 'fibreglass', 'glass', 'paint', 'labour', 'metal']
