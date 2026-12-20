import { cn } from "@/lib/format";

export function MarketAnalysisGraphic({ className }: { className?: string }) {
  // Precomputed radial tick marks around center (100, 80) at radius 56..62
  const ticks = Array.from({ length: 36 }, (_, i) => {
    const angle = (i * 10 * Math.PI) / 180;
    const x1 = 100 + Math.cos(angle) * 55;
    const y1 = 80 + Math.sin(angle) * 55;
    const x2 = 100 + Math.cos(angle) * 61;
    const y2 = 80 + Math.sin(angle) * 61;
    return { x1: x1.toFixed(2), y1: y1.toFixed(2), x2: x2.toFixed(2), y2: y2.toFixed(2) };
  });

  return (
    <svg
      viewBox="0 0 200 160"
      preserveAspectRatio="xMidYMid meet"
      aria-hidden="true"
      className={cn("h-full w-full overflow-visible", className)}
    >
      {/* Radial tick ring */}
      <g stroke="#78A7FF" strokeWidth="1.4" strokeLinecap="round" opacity="0.7">
        {ticks.map((t, idx) => (
          <line key={idx} x1={t.x1} y1={t.y1} x2={t.x2} y2={t.y2} />
        ))}
      </g>

      {/* Highlighted top-right segment (#003FD9) - gently separates on card hover */}
      <path
        d="M 103 33 A 47 47 0 0 1 146 72 L 125 75 A 26 26 0 0 0 103 54 Z"
        fill="#003FD9"
        className="transition-transform duration-300 ease-out group-hover/card:translate-x-[3px] group-hover/card:-translate-y-[3px] motion-reduce:transition-none"
      />

      {/* Bottom-right segment (#D9E8FF) */}
      <path
        d="M 146 80 A 46 46 0 0 1 116 123 L 109 104 A 26 26 0 0 0 126 80 Z"
        fill="#D9E8FF"
        className="transition-transform duration-300 ease-out group-hover/card:translate-x-[2px] group-hover/card:translate-y-[2px] motion-reduce:transition-none"
      />

      {/* Bottom-left segment (#78A7FF) */}
      <path
        d="M 109 125 A 46 46 0 0 1 58 98 L 76 90 A 26 26 0 0 0 104 105 Z"
        fill="#78A7FF"
        className="transition-transform duration-300 ease-out group-hover/card:-translate-x-[2px] group-hover/card:translate-y-[2px] motion-reduce:transition-none"
      />

      {/* Top-left segment (#A8C8FF) */}
      <path
        d="M 55 91 A 46 46 0 0 1 96 34 L 97 54 A 26 26 0 0 0 74 85 Z"
        fill="#A8C8FF"
        className="transition-transform duration-300 ease-out group-hover/card:-translate-x-[2px] group-hover/card:-translate-y-[2px] motion-reduce:transition-none"
      />

      {/* Clean white center */}
      <circle cx="100" cy="80" r="24" fill="#FFFFFF" />
    </svg>
  );
}
