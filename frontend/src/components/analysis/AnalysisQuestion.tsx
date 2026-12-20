import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/input";

interface AnalysisQuestionProps {
  value: string;
  onChange: (value: string) => void;
}

export function AnalysisQuestion({ value, onChange }: AnalysisQuestionProps) {
  return (
    <div className="space-y-2">
      <Label htmlFor="analysis-question" className="text-[14px] font-semibold text-[#0B1B45]">
        Specific question (optional)
      </Label>
      <Textarea
        id="analysis-question"
        maxLength={1000}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="Is there demand for custom cakes near Benz Circle?"
        className="min-h-[90px] w-full rounded-[12px] border-[#D0D5DD] bg-white p-4 text-[14px] text-[#0B1B45] placeholder:text-[#667085] focus-visible:border-[#155EEF] focus-visible:ring-2 focus-visible:ring-[#155EEF]/15"
      />
    </div>
  );
}
