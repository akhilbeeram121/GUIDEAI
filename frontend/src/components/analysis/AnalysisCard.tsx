import { Check } from "lucide-react";
import type { ComponentType } from "react";

import { cn } from "@/lib/format";

export interface AnalysisCardOption {
  key: string;
  title: string;
  description: string;
  Graphic: ComponentType<{ className?: string }>;
}

interface AnalysisCardProps {
  option: AnalysisCardOption;
  checked: boolean;
  onToggle: (key: string) => void;
}

export function AnalysisCard({ option, checked, onToggle }: AnalysisCardProps) {
  const { key, title, description, Graphic } = option;
  const inputId = `analysis-area-${key}`;

  return (
    <label
      htmlFor={inputId}
      className={cn(
        "group/card relative flex min-h-[220px] cursor-pointer flex-col items-center justify-between rounded-[14px] border px-3.5 py-5 text-center transition-all duration-180 ease-out focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-[#155EEF]",
        checked
          ? "border-[#76A7FF] bg-[#F8FBFF]"
          : "border-[#E2E8F0] bg-white hover:-translate-y-[2px] hover:border-[#76A7FF] hover:shadow-sm",
      )}
    >
      <input
        id={inputId}
        type="checkbox"
        checked={checked}
        onChange={() => onToggle(key)}
        className="sr-only"
      />

      <span
        aria-hidden="true"
        className={cn(
          "absolute top-3.5 right-3.5 grid size-5 place-items-center rounded-[5px] border transition-colors duration-150",
          checked ? "border-[#155EEF] bg-[#155EEF] text-white" : "border-[#CBD5E1] bg-white text-transparent",
        )}
      >
        <Check className="size-3.5 stroke-[2.5]" />
      </span>

      <div className="mx-auto flex h-[125px] w-full max-w-[160px] items-center justify-center transition-transform duration-180 ease-out group-hover/card:scale-[1.03] motion-reduce:transition-none">
        <Graphic />
      </div>

      <div className="mt-2 space-y-1">
        <span className="block text-[16px] leading-snug font-semibold text-[#0B1B45]">{title}</span>
        <span className="block text-[13px] leading-snug text-[#667085]">{description}</span>
      </div>
    </label>
  );
}
