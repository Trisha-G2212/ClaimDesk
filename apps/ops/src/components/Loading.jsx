/** Inline loading note; keeps layout stable instead of spinning wheels. */
export default function Loading({ label = 'Loading…' }) {
  return (
    <p className="loading" role="status">
      {label}
    </p>
  )
}
