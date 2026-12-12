/** Reassuring, actionable error line with retry — never a dead end. */
export default function ErrorNote({ message, onRetry }) {
  return (
    <div className="error-note" role="alert">
      <p>{message}</p>
      {onRetry ? (
        <button type="button" className="btn btn-ghost btn-sm" onClick={onRetry}>
          Try again
        </button>
      ) : null}
    </div>
  )
}
