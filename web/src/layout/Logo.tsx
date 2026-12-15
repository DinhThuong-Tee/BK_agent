// The app's mark: an open book with a spark above it (study + assistant), on the accent square. Colours come from
// the theme variables through classes (styles/bk-ui.css); the favicon in index.html is the same drawing.
export function Logo({ size = 30 }: { size?: number }) {
  return (
    <svg className="app-logo" viewBox="0 0 32 32" width={size} height={size} aria-hidden="true" focusable="false">
      <rect className="app-logo-bg" width="32" height="32" rx="9" />
      <path className="app-logo-ink" d="M7.5 12.4c2.9-1.3 5.8-1.1 8.5.7 2.7-1.8 5.6-2 8.5-.7v11c-2.9-1.3-5.8-1.1-8.5.7-2.7-1.8-5.6-2-8.5-.7Z" />
      <path className="app-logo-ink" d="M16 13.1v11" />
      <path className="app-logo-spark" d="M16 4.3l.95 1.85 1.85.95-1.85.95L16 9.9l-.95-1.85-1.85-.95 1.85-.95Z" />
    </svg>
  );
}
