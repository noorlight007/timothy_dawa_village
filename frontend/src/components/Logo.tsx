/** Dawa Village mark. The same artwork is used for the favicon in public/favicon.svg. */
export function Logo({ className = "h-10 w-10" }: { className?: string }) {
  return <img src="/favicon.svg" alt="" className={`shrink-0 ${className}`} />;
}
