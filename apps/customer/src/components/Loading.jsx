/** Inline loading note; keeps layout stable. */
export default function Loading({ label = 'Loading…' }) {
  return (
    <p className="loading" role="status">
      {label}
    </p>
  )
}
