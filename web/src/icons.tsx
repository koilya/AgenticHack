// Icons drawn in the Hang design (20x20 grid, round strokes), copied path for path.
import type { ReactNode } from "react";

const paths: Record<string, ReactNode> = {
  shield: (
    <>
      <path d="M10 2.5l6 2.5v4.5c0 4-2.6 6.8-6 8-3.4-1.2-6-4-6-8V5z" />
      <path d="M7.5 10l2 2 3.5-3.5" />
    </>
  ),
  lock: (
    <>
      <rect x="4" y="9" width="12" height="8" rx="1.5" />
      <path d="M7 9V6.5a3 3 0 016 0V9" />
    </>
  ),
  link: (
    <>
      <path d="M8 12l4-4" />
      <path d="M9 5.5l1-1a3 3 0 014.2 4.2l-1 1M11 14.5l-1 1a3 3 0 01-4.2-4.2l1-1" />
    </>
  ),
  linkBroken: (
    <>
      <path d="M8 12l4-4" />
      <path d="M9 5.5l1-1a3 3 0 014.2 4.2M11 14.5l-1 1a3 3 0 01-4.2-4.2" />
      <path d="M15 15l3 3M2 2l3 3" />
    </>
  ),
  chevronRight: <path d="M8 5l5 5-5 5" />,
  chevronDown: <path d="M5 8l5 5 5-5" />,
  switch: <path d="M4 7h11l-3-3M16 13H5l3 3" />,
  signOut: <path d="M8 4H4v12h4M13 6l4 4-4 4M17 10H8" />,
  check: <path d="M4 10.5l3.5 3.5L16 6" />,
  warning: (
    <>
      <path d="M10 3l8 14H2z" />
      <path d="M10 8.5v3.5M10 14.6v.1" />
    </>
  ),
  missing: <circle cx="10" cy="10" r="6.5" strokeDasharray="2.6 2.6" />,
  send: <path d="M3 10l14-6-5 14-2.5-5.5z" />,
  code: <path d="M7 6l-4 4 4 4M13 6l4 4-4 4" />,
  globe: (
    <>
      <circle cx="10" cy="10" r="7" />
      <path d="M3 10h14M10 3c2 2.2 2.8 4.5 2.8 7S12 14.8 10 17c-2-2.2-2.8-4.5-2.8-7S8 5.2 10 3z" />
    </>
  ),
  document: (
    <>
      <path d="M6 2.5h5.5L15 6v11.5H6z" />
      <path d="M11 2.5V6h4" />
    </>
  ),
  pencil: <path d="M13.5 3.5l3 3L7 16H4v-3z" />,
  plus: <path d="M10 4v12M4 10h12" />,
  x: <path d="M5.5 5.5l9 9M14.5 5.5l-9 9" />,
  upload: (
    <>
      <path d="M10 13V4M6.5 7.5L10 4l3.5 3.5" />
      <path d="M4 13v3h12v-3" />
    </>
  ),
  info: (
    <>
      <circle cx="10" cy="10" r="7" />
      <path d="M10 6.5v4M10 13.4v.1" />
    </>
  ),
  eyeOff: (
    <>
      <path d="M3 3l14 14" />
      <path d="M6.5 6.6C4.6 7.7 3 10 3 10s2.7 5 7 5c1.4 0 2.6-.5 3.6-1.1M9 5.1c.3 0 .6-.1 1-.1 4.3 0 7 5 7 5s-.6 1.2-1.7 2.4" />
    </>
  ),
  eye: (
    <>
      <path d="M3 10s2.7-5 7-5 7 5 7 5-2.7 5-7 5-7-5-7-5z" />
      <circle cx="10" cy="10" r="2.2" />
    </>
  ),
  robot: (
    <>
      <rect x="4" y="7" width="12" height="9" rx="2" />
      <path d="M10 4v3M7.5 11.2v.1M12.5 11.2v.1" />
    </>
  ),
  person: (
    <>
      <circle cx="10" cy="7" r="3" />
      <path d="M4 17c1-3 3.5-4.5 6-4.5s5 1.5 6 4.5" />
    </>
  ),
  play: <path d="M6 4l10 6-10 6z" />,
  trend: <path d="M4 14l5-5 3 3 4-5" />,
  question: (
    <>
      <circle cx="10" cy="10" r="7" />
      <path d="M8 8a2 2 0 113 1.7c-.7.4-1 .9-1 1.6M10 13.6v.1" />
    </>
  ),
  clock: (
    <>
      <circle cx="10" cy="10" r="7" />
      <path d="M10 6v4l2.5 2" />
    </>
  ),
  pause: <path d="M7.5 5v10M12.5 5v10" />,
};

export type IconName = keyof typeof paths;

export function Icon({
  name,
  size,
  strokeWidth = 1.8,
  style,
}: {
  name: IconName;
  size?: number;
  strokeWidth?: number;
  style?: React.CSSProperties;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      style={style}
    >
      {paths[name]}
    </svg>
  );
}

export function Logo({ size = 30 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 28 28" aria-hidden="true">
      {/* An open hand holding a coin. */}
      <rect x="1" y="1" width="26" height="26" rx="8" fill="#17191E" />
      <g stroke="#FFFFFF" strokeWidth="2.1" strokeLinecap="round" fill="none">
        <path d="M9.6 14.2V9.4" />
        <path d="M12.5 13.2V7.3" />
        <path d="M15.4 13.2V7.6" />
        <path d="M18.3 14.2V9.8" />
        <path d="M18.3 15.2l1.9-2.1" />
      </g>
      <path d="M8.5 13.4h11v3.9a5.6 5.6 0 0 1-5.6 5.6h-.1a5.3 5.3 0 0 1-5.3-5.3z" fill="#FFFFFF" />
      <circle cx="14" cy="17.6" r="2.3" fill="#E8A65D" />
    </svg>
  );
}
