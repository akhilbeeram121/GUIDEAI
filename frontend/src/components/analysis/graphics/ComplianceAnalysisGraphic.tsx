import { cn } from "@/lib/format";

export function ComplianceAnalysisGraphic({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 200 160"
      preserveAspectRatio="xMidYMid meet"
      aria-hidden="true"
      className={cn("h-full w-full overflow-visible", className)}
    >
      {/* Back document */}
      <rect
        x="68"
        y="26"
        width="74"
        height="92"
        rx="6"
        fill="#EFF6FF"
        stroke="#A8C8FF"
        strokeWidth="1.6"
      />

      {/* Front document */}
      <rect
        x="50"
        y="38"
        width="74"
        height="94"
        rx="6"
        fill="#FFFFFF"
        stroke="#155EEF"
        strokeWidth="1.8"
      />

      {/* Horizontal document detail lines */}
      <g stroke="#4F87F8" strokeWidth="2.2" strokeLinecap="round">
        <line x1="64" y1="58" x2="108" y2="58" />
        <line x1="64" y1="71" x2="102" y2="71" />
        <line x1="64" y1="84" x2="94" y2="84" />
        <line x1="64" y1="97" x2="88" y2="97" stroke="#A8C8FF" />
      </g>

      {/* Outlined verification shield */}
      <path
        d="M 134 74 L 158 83 V 104 C 158 121 146 132 134 137 C 122 132 110 121 110 104 V 83 Z"
        fill="#FFFFFF"
        stroke="#003FD9"
        strokeWidth="2.4"
        strokeLinejoin="round"
      />

      {/* Verification checkmark */}
      <path
        d="M 124 105 L 131 112 L 145 97"
        fill="none"
        stroke="#003FD9"
        strokeWidth="2.8"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeDasharray="36"
        strokeDashoffset="0"
        className="transition-all duration-300 ease-out group-hover/card:scale-105 motion-reduce:transition-none"
        style={{ transformOrigin: "134px 105px" }}
      />
    </svg>
  );
}
