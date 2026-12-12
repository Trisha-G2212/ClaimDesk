import { STATUS_META } from '../status.js'

/** Dot + small-caps label. The single status presentation used everywhere. */
export default function StatusBadge({ status, size = 'md' }) {
  const meta = STATUS_META[status] || { label: status, tone: 'neutral' }
  return (
    <span className={`status status-${meta.tone} status-${size}`}>
      <span className="status-dot" aria-hidden="true" />
      {meta.label}
    </span>
  )
}
