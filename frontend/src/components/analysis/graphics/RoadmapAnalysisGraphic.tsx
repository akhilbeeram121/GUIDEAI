import { cn } from "@/lib/format";

export function RoadmapAnalysisGraphic({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 200 160"
      preserveAspectRatio="xMidYMid meet"
      aria-hidden="true"
      className={cn("h-full w-full overflow-visible", className)}
    >
      {/* Thin vertical starting axis */}
      <line x1="36" y1="30" x2="36" y2="132" stroke="#155EEF" strokeWidth="1.8" strokeLinecap="round" />

      {/* Dotted milestone line */}
      <line
        x1="36"
        y1="44"
        x2="156"
        y2="44"
        stroke="#4F87F8"
        strokeWidth="1.8"
        strokeDasharray="3 5"
        strokeLinecap="round"
        className="transition-all duration-350 ease-out group-hover/card:stroke-[#003FD9] motion-reduce:transition-none"
      />

      {/* Three circular milestone nodes */}
      <g fill="#FFFFFF" stroke="#155EEF" strokeWidth="2.2">
        <circle cx="58" cy="44" r="4" />
        <circle cx="100" cy="44" r="4" />
        <circle cx="138" cy="44" r="4" />
      </g>

      {/* Completion flag at end */}
      <g>
        <line x1="156" y1="24" x2="156" y2="48" stroke="#003FD9" strokeWidth="2" strokeLinecap="round" />
        <polygon points="156,24 176,30 156,37" fill="#003FD9" />
      </g>

      {/* Staggered Gantt progress bars */}
      <rect
        x="40"
        y="64"
        width="68"
        height="16"
        rx="4"
        fill="#003FD9"
        className="transition-transform duration-300 ease-out group-hover/card:translate-x-[3px] motion-reduce:transition-none"
      />
      <rect
        x="68"
        y="88"
        width="66"
        height="16"
        rx="4"
        fill="#78A7FF"
        className="transition-transform duration-300 ease-out group-hover/card:translate-x-[3px] motion-reduce:transition-none"
      />
      <rect
        x="96"
        y="112"
        width="66"
        height="16"
        rx="4"
        fill="#D9E8FF"
        className="transition-transform duration-300 ease-out group-hover/card:translate-x-[3px] motion-reduce:transition-none"
      />
    </svg>
  );
}
