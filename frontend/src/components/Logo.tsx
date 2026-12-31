/** Dawa Village mark. The same artwork is used for the favicon in public/favicon.svg. */
export function Logo({
  className = "h-10 w-10",
  animated = false,
}: {
  className?: string;
  /** Draws the villa and then grows the leaves, once, when the logo appears. */
  animated?: boolean;
}) {
  if (!animated) return <img src="/favicon.svg" alt="" className={`shrink-0 ${className}`} />;

  return (
    <svg viewBox="0 0 64 64" aria-hidden="true" className={`logo-draw shrink-0 ${className}`}>
      <rect width="64" height="64" rx="14" fill="#144535" />
      <g fill="none" stroke="#F4EFE2" strokeLinecap="round" strokeLinejoin="round">
        <path pathLength={1} strokeWidth="6" d="M9 31 32 12l23 19" />
        <path pathLength={1} strokeWidth="5" d="M16 32v20h32V32" />
        <path pathLength={1} strokeWidth="3" d="M32 51V38" />
      </g>
      <g fill="#F4EFE2">
        <path d="M32 40c-6-4-6-11 1.500-16C38 30 38 36 32 40Z" />
        <path d="M31 48c-6 0-10-3.500-10.500-9.500C27 38.500 31 42 31 48Z" />
        <path d="M33 48c6 0 10-3.500 10.500-9.500C37 38.500 33 42 33 48Z" />
      </g>
    </svg>
  );
}
