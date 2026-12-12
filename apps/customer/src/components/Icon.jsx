/**
 * Hand-drawn-feel inline icon set — no icon library, one 24px grid, currentColor.
 * Strokes only (1.6), round caps: reads as printed linework on paper, not UI chrome.
 */
const PATHS = {
  shield: <path d="M12 3l7 2.6v5.1c0 4.6-3 8.4-7 10.3-4-1.9-7-5.7-7-10.3V5.6L12 3z" />,
  file: (
    <>
      <path d="M7 3.8h6.5L18 8.3v11.9H7z" />
      <path d="M13.5 3.8v4.5H18M9.5 12h5M9.5 15.5h5" />
    </>
  ),
  car: (
    <>
      <path d="M4.5 13.5l1.6-4.6c.3-.8 1-1.4 1.9-1.4h8c.9 0 1.6.6 1.9 1.4l1.6 4.6" />
      <path d="M4.5 13.5h15v4h-2.2M4.5 17.5v-4M6.7 17.5h10.6" />
      <circle cx="8" cy="17.7" r="1.6" />
      <circle cx="16" cy="17.7" r="1.6" />
    </>
  ),
  clock: (
    <>
      <circle cx="12" cy="12" r="8.2" />
      <path d="M12 7.2V12l3.2 2" />
    </>
  ),
  check: <path d="M5 12.8l4.4 4.2L19 7.5" />,
  alert: (
    <>
      <path d="M12 4.2L21 19H3L12 4.2z" />
      <path d="M12 10v4.2M12 16.8v.4" />
    </>
  ),
  search: (
    <>
      <circle cx="11" cy="11" r="6.2" />
      <path d="M15.6 15.6L20 20" />
    </>
  ),
  arrow: <path d="M5 12h13m-5-5l5 5-5 5" />,
  bolt: <path d="M13.2 3.5L6 13.6h4.6L10 20.5l7.4-10.4h-4.8l.6-6.6z" />,
  pin: (
    <>
      <path d="M12 21s-6.4-5.4-6.4-10A6.4 6.4 0 0 1 12 4.6 6.4 6.4 0 0 1 18.4 11c0 4.6-6.4 10-6.4 10z" />
      <circle cx="12" cy="11" r="2.3" />
    </>
  ),
  key: (
    <>
      <circle cx="7.5" cy="12" r="3.5" />
      <path d="M11 12h9.5M17.2 12v2.8M20 12v2.2" />
    </>
  ),
  drop: <path d="M12 3.6S6.2 10 6.2 14a5.8 5.8 0 0 0 11.6 0C17.8 10 12 3.6 12 3.6z" />,
  glass: (
    <>
      <path d="M5 8.4C5 6.7 6.3 5.8 8 5.5c1.3-.2 2.6-.3 4-.3s2.7.1 4 .3c1.7.3 3 1.2 3 2.9V15H5V8.4z" />
      <path d="M12 5.4l-1.5 3.1 2.2-.6-.9 3.2" />
    </>
  ),
  star: (
    <path d="M12 3.8l1.7 4.9 4.9 1.7-4.9 1.7L12 17l-1.7-4.9-4.9-1.7 4.9-1.7L12 3.8z" />
  ),
}

export default function Icon({ name, size = 20, className = '' }) {
  return (
    <svg
      className={`icon ${className}`}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {PATHS[name] || PATHS.shield}
    </svg>
  )
}
