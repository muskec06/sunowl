import { useId } from "react";

/** SunOwl mark: an owl in front of a rising sun; its eyes are suns, its chest feathers solar panels. */
export function SunOwlMark({ size = 32, className = "" }: { size?: number; className?: string }) {
  const id = useId().replace(/:/g, "");
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" className={className} aria-hidden="true" focusable="false">
      <defs>
        <linearGradient id={`${id}bg`} x1="0" y1="0" x2="64" y2="64" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#16233F" />
          <stop offset="1" stopColor="#070C18" />
        </linearGradient>
        <linearGradient id={`${id}sun`} x1="32" y1="6" x2="32" y2="46" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#FFD866" />
          <stop offset="1" stopColor="#F07A16" />
        </linearGradient>
      </defs>
      <rect width="64" height="64" rx="15" fill={`url(#${id}bg)`} />
      <g stroke="#F7A21B" strokeWidth="2.4" strokeLinecap="round">
        <path d="M32 4.5 V8.5" />
        <path d="M17.2 9.8 L19.4 13.2" />
        <path d="M46.8 9.8 L44.6 13.2" />
        <path d="M7 20.5 L10.6 22.3" />
        <path d="M57 20.5 L53.4 22.3" />
      </g>
      <circle cx="32" cy="30" r="18.5" fill={`url(#${id}sun)`} />
      <path
        d="M16.5 30 L18.6 19.8 L25.4 24.6 Q32 22.6 38.6 24.6 L45.4 19.8 L47.5 30 Q50.5 40 46.5 48 Q41.5 57.5 32 58.5 Q22.5 57.5 17.5 48 Q13.5 40 16.5 30 Z"
        fill="#0B1120"
      />
      <path
        d="M32 29.5 Q27.5 26 23.8 26.6 Q17.6 27.8 17.9 34.6 Q18.6 41 24.6 41.6 Q29.4 41.8 32 38 Q34.6 41.8 39.4 41.6 Q45.4 41 46.1 34.6 Q46.4 27.8 40.2 26.6 Q36.5 26 32 29.5 Z"
        fill="#1C2B4A"
      />
      <g fill="#FFC23D">
        <circle cx="24.6" cy="34" r="5" />
        <circle cx="39.4" cy="34" r="5" />
      </g>
      <g fill="#0B1120">
        <circle cx="24.6" cy="34" r="2.3" />
        <circle cx="39.4" cy="34" r="2.3" />
      </g>
      <g fill="#FFF3D1">
        <circle cx="25.6" cy="33" r="0.8" />
        <circle cx="40.4" cy="33" r="0.8" />
      </g>
      <path d="M32 38.6 L30 41.4 L32 44.4 L34 41.4 Z" fill="#F7A21B" />
      <g fill="#1C2B4A">
        <path d="M24.5 47.5 H39.5 L38.4 50.3 H25.6 Z" />
        <path d="M26.4 51.6 H37.6 L36.6 54.2 H27.4 Z" />
      </g>
    </svg>
  );
}

/** Mark + wordmark ("Sun" in the text colour, "Owl" in the brand gradient). */
export function Logo({ size = 32, tagline }: { size?: number; tagline?: string }) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <SunOwlMark size={size} className="shrink-0 drop-shadow-[0_4px_12px_rgba(247,162,27,0.25)]" />
      <span className="leading-tight">
        <span className="block font-bold tracking-tight" style={{ fontSize: size * 0.62 }}>
          Sun<span className="brand-text">Owl</span>
        </span>
        {tagline ? <span className="block text-xs font-normal text-muted">{tagline}</span> : null}
      </span>
    </span>
  );
}
