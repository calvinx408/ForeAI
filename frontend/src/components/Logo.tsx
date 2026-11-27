interface LogoProps {
  size?: number;
}

// A flag on the hole: the mark for ForeAI, drawn in the app's accent colors.
export default function Logo({ size = 40 }: LogoProps) {
  return (
    <svg
      className="logo-mark"
      width={size}
      height={size}
      viewBox="0 0 48 48"
      aria-hidden="true"
      focusable="false"
    >
      <defs>
        <linearGradient id="foreai-logo-bg" x1="0" y1="0" x2="48" y2="48" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#c8f535" />
          <stop offset="1" stopColor="#3ddc84" />
        </linearGradient>
      </defs>
      <rect width="48" height="48" rx="14" fill="url(#foreai-logo-bg)" />
      <ellipse cx="17" cy="38.5" rx="7" ry="2.4" fill="#0a1208" opacity="0.28" />
      <line x1="17" y1="10" x2="17" y2="38" stroke="#0a1208" strokeWidth="3" strokeLinecap="round" />
      <path d="M19.5 10.5 L35 16.5 L19.5 22.5 Z" fill="#0a1208" strokeLinejoin="round" />
    </svg>
  );
}
