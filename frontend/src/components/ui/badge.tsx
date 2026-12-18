import { cva, type VariantProps } from "class-variance-authority";
import * as React from "react";

import { cn } from "@/lib/format";

export const badgeVariants = cva("inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium whitespace-nowrap [&_svg]:size-3.5", {
  variants: {
    tone: {
      neutral: "border-border bg-muted text-foreground/80",
      info: "border-[#cfe1fb] bg-secondary text-navy",
      success: "border-[#bbe5c8] bg-[#ecf8f0] text-[#14632f]",
      warning: "border-[#f5d9b3] bg-[#fff5e8] text-[#8a4b00]",
      danger: "border-[#f4c7c7] bg-[#fdf0f0] text-[#9b1c1c]",
      accent: "border-[#ffd29e] bg-[#fff2e0] text-[#7a3d00]",
      outline: "border-border bg-card text-foreground",
    },
  },
  defaultVariants: { tone: "neutral" },
});

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement>, VariantProps<typeof badgeVariants> {}

export function Badge({ className, tone, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ tone }), className)} {...props} />;
}
