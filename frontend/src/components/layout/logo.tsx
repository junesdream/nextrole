// A Korean seal (dojang) with the letter N.
// app/icon.svg is the same drawing: change both together.
export function Logo({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className={className}>
      <rect x="1" y="1" width="22" height="22" rx="6" fill="#b3342d" />
      <path
        d="M7.5 17V7L16.5 17V7"
        fill="none"
        stroke="#fff"
        strokeWidth="2.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
