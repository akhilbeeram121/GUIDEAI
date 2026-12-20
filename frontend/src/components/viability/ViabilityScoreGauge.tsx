import { Info } from "lucide-react";
import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Tooltip } from "@/components/ui/misc";
import { dateTime } from "@/lib/format";
import { cn } from "@/lib/format";

const SEGMENTS = [
  { from: 0, to: 39, color: "#DC2626", label: "High Risk" },
  { from: 40, to: 54, color: "#F97316", label: "Weak Viability" },
  { from: 55, to: 69, color: "#EAB308", label: "Needs Improvement" },
  { from: 70, to: 84, color: "#16A34A", label: "Promising" },
  { from: 85, to: 100, color: "#059669", label: "Strong Viability" },
] as const;

const CONFIDENCE_LABEL: Record<string, { label: string; tone: "success" | "info" | "warning" | "neutral" }> = {
  high_confidence: { label: "High Confidence", tone: "success" },
  moderate_confidence: { label: "Moderate Confidence", tone: "info" },
  low_confidence: { label: "Low Confidence", tone: "warning" },
  insufficient_evidence: { label: "Insufficient Evidence", tone: "neutral" },
};

function polarToCartesian(cx: number, cy: number, r: number, angleDeg: number) {
  const rad = ((angleDeg - 90) * Math.PI) / 180;
  return { x: cx + r * Math.cos(rad), y: cy + r * Math.sin(rad) };
}

function describeArc(cx: number, cy: number, r: number, startAngle: number, endAngle: number) {
  const start = polarToCartesian(cx, cy, r, endAngle);
  const end = polarToCartesian(cx, cy, r, startAngle);
  const largeArc = endAngle - startAngle <= 180 ? "0" : "1";
  return `M ${start.x.toFixed(2)} ${start.y.toFixed(2)} A ${r} ${r} 0 ${largeArc} 0 ${end.x.toFixed(2)} ${end.y.toFixed(2)}`;
}

interface ViabilityScoreGaugeProps {
  score: number | null;
  classification: string;
  confidence: string;
  confidenceExplanation?: string;
  analyzedAt: string;
  timezone?: string;
  animate?: boolean;
  compact?: boolean;
}

export function ViabilityScoreGauge({
  score,
  classification,
  confidence,
  confidenceExplanation,
  analyzedAt,
  timezone,
  animate = true,
  compact = false,
}: ViabilityScoreGaugeProps) {
  const target = score !== null ? Math.max(0, Math.min(100, score)) : 0;
  const [displayScore, setDisplayScore] = useState(animate && score !== null ? 0 : target);

  useEffect(() => {
    if (score === null) {
      setDisplayScore(0);
      return;
    }
    const reduced = typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (!animate || reduced) {
      setDisplayScore(target);
      return;
    }
    let frame = 0;
    const duration = 1300;
    const start = performance.now();
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      setDisplayScore(Math.round(target * eased));
      if (t < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [score, target, animate]);

  // 240-degree arc from -120deg to +120deg
  const cx = 130;
  const cy = 120;
  const r = 92;
  const pointerAngle = -120 + (displayScore / 100) * 240;
  const pointerPos = polarToCartesian(cx, cy, r, pointerAngle);
  const confMeta = CONFIDENCE_LABEL[confidence] ?? CONFIDENCE_LABEL.insufficient_evidence;

  return (
    <div className={cn("flex flex-col items-center text-center", compact ? "py-2" : "py-4")}>
      <div className="mb-2 flex items-center gap-1.5">
        <span className={cn("font-semibold text-[#0B1B45]", compact ? "text-sm" : "text-base")}>
          Business Viability Score
        </span>
        <Tooltip content="This score evaluates your current business plan using available market, financial, competitive and operational evidence. It does not guarantee success.">
          <button
            type="button"
            aria-label="About Business Viability Score"
            className="inline-flex size-5 cursor-pointer items-center justify-center rounded-full text-[#667085] hover:bg-[#F1F5F9] hover:text-[#0B1B45]"
          >
            <Info className="size-3.5" />
          </button>
        </Tooltip>
      </div>

      <div className={cn("relative w-full", compact ? "max-w-[200px]" : "max-w-[260px]")}>
        <svg viewBox="0 0 260 195" className="w-full overflow-visible" role="img" aria-label={score !== null ? `Business Viability Score ${score} out of 100, ${classification}` : "Insufficient evidence to calculate viability score"}>
          {SEGMENTS.map((seg) => {
            const startA = -120 + (seg.from / 100) * 240 + 1.5;
            const endA = -120 + (seg.to / 100) * 240 - 1.5;
            return (
              <path
                key={seg.label}
                d={describeArc(cx, cy, r, startA, endA)}
                fill="none"
                stroke={seg.color}
                strokeWidth="16"
                strokeLinecap="round"
                opacity={score === null ? 0.25 : 0.92}
              />
            );
          })}

          {score !== null ? (
            <g>
              <circle cx={pointerPos.x} cy={pointerPos.y} r="9" fill="#FFFFFF" stroke="#0B1B45" strokeWidth="3.5" />
            </g>
          ) : null}

          <text
            x={cx}
            y={cy + 2}
            textAnchor="middle"
            className="fill-[#0B1B45] font-bold"
            style={{ fontSize: score !== null ? "46px" : "28px" }}
          >
            {score !== null ? displayScore : "—"}
          </text>
          <text x={cx} y={cy + 26} textAnchor="middle" className="fill-[#667085] text-[13px] font-medium">
            {score !== null ? "out of 100" : "Score pending"}
          </text>
        </svg>
      </div>

      <p className={cn("font-semibold text-[#0B1B45]", compact ? "text-base" : "text-lg")}>{classification}</p>

      <div className="mt-2 flex flex-wrap items-center justify-center gap-2">
        <Badge tone={confMeta.tone}>Evidence confidence: {confMeta.label}</Badge>
      </div>

      {confidenceExplanation && !compact ? (
        <p className="mt-2 max-w-xs text-xs text-[#667085]">{confidenceExplanation}</p>
      ) : null}

      <p className="mt-1.5 text-[11px] text-[#667085]">
        Based on latest analysis · {dateTime(analyzedAt, timezone)}
      </p>
    </div>
  );
}
