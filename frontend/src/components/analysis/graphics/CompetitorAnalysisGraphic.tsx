import { cn } from "@/lib/format";

export function CompetitorAnalysisGraphic({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 200 160"
      preserveAspectRatio="xMidYMid meet"
      aria-hidden="true"
      className={cn("h-full w-full overflow-visible", className)}
    >
      {/* Isometric folded map panels */}
      <g stroke="#155EEF" strokeWidth="1.5" strokeLinejoin="round">
        <polygon points="32,102 68,86 100,104 64,122" fill="#EFF6FF" />
        <polygon points="68,86 100,72 132,88 100,104" fill="#D9E8FF" />
        <polygon points="100,104 132,88 168,104 136,122" fill="#EFF6FF" />
        <polygon points="64,122 100,104 136,122 100,140" fill="#D9E8FF" />
      </g>

      {/* Subtle geometric grid lines */}
      <g stroke="#78A7FF" strokeWidth="1" strokeLinecap="round" opacity="0.75">
        <line x1="49" y1="95" x2="82" y2="113" />
        <line x1="84" y1="79" x2="116" y2="96" />
        <line x1="118" y1="96" x2="152" y2="113" />
      </g>

      {/* Secondary light blue location marker */}
      <g className="transition-transform duration-300 ease-out group-hover/card:-translate-y-[3px] motion-reduce:transition-none">
        <path
          d="M 134 52 C 125.7 52 119 58.7 119 67 C 119 78.2 134 92 134 92 C 134 92 149 78.2 149 67 C 149 58.7 142.3 52 134 52 Z"
          fill="#78A7FF"
          stroke="#4F87F8"
          strokeWidth="1.2"
        />
        <circle cx="134" cy="67" r="5.5" fill="#FFFFFF" />
      </g>

      {/* Primary dark blue location marker */}
      <g className="transition-transform duration-300 ease-out group-hover/card:-translate-y-[3px] motion-reduce:transition-none">
        <path
          d="M 78 34 C 66.4 34 57 43.4 57 55 C 57 70.6 78 92 78 92 C 78 92 99 70.6 99 55 C 99 43.4 89.6 34 78 34 Z"
          fill="#003FD9"
        />
        <circle cx="78" cy="55" r="7.5" fill="#FFFFFF" />
      </g>
    </svg>
  );
}
