import { cn } from "@/lib/format";

export function FinancialAnalysisGraphic({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 200 160"
      preserveAspectRatio="xMidYMid meet"
      aria-hidden="true"
      className={cn("h-full w-full overflow-visible", className)}
    >
      {/* Ascending bars (light to dark blue) */}
      <rect
        x="42"
        y="98"
        width="22"
        height="32"
        rx="4"
        fill="#D9E8FF"
        className="origin-bottom transition-transform duration-300 ease-out group-hover/card:scale-y-[1.06] motion-reduce:transition-none"
      />
      <rect
        x="73"
        y="84"
        width="22"
        height="46"
        rx="4"
        fill="#A8C8FF"
        className="origin-bottom transition-transform duration-300 ease-out group-hover/card:scale-y-[1.06] motion-reduce:transition-none"
      />
      <rect
        x="104"
        y="70"
        width="22"
        height="60"
        rx="4"
        fill="#78A7FF"
        className="origin-bottom transition-transform duration-300 ease-out group-hover/card:scale-y-[1.06] motion-reduce:transition-none"
      />
      <rect
        x="135"
        y="52"
        width="22"
        height="78"
        rx="4"
        fill="#003FD9"
        className="origin-bottom transition-transform duration-300 ease-out group-hover/card:scale-y-[1.06] motion-reduce:transition-none"
      />

      {/* Subtle horizontal baseline */}
      <line x1="30" y1="130" x2="170" y2="130" stroke="#A8C8FF" strokeWidth="1.8" strokeLinecap="round" />

      {/* Upward-trending line */}
      <polyline
        points="42,84 82,66 118,48 158,32"
        fill="none"
        stroke="#003FD9"
        strokeWidth="2.4"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeDasharray="150"
        strokeDashoffset="0"
        className="transition-all duration-350 ease-out group-hover/card:translate-y-[-2px] motion-reduce:transition-none"
      />

      {/* Circular data points with white centers */}
      <g
        fill="#FFFFFF"
        stroke="#003FD9"
        strokeWidth="2.4"
        className="transition-transform duration-350 ease-out group-hover/card:translate-y-[-2px] motion-reduce:transition-none"
      >
        <circle cx="42" cy="84" r="4.5" />
        <circle cx="82" cy="66" r="4.5" />
        <circle cx="118" cy="48" r="4.5" />
        <circle cx="158" cy="32" r="4.5" />
      </g>
    </svg>
  );
}
