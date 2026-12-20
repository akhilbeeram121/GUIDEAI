import { BarChart3, Coins, Scale, ShieldCheck, Store, TrendingUp } from "lucide-react";
import { Link } from "react-router";

import { useLocale, type MessageKey } from "@/lib/i18n";

const MODULES: { key: string; labelKey: MessageKey; to: string; icon: typeof Store }[] = [
  { key: "profile", labelKey: "modules.businessProfile", to: "profile", icon: Store },
  { key: "market", labelKey: "modules.marketResearch", to: "market", icon: BarChart3 },
  { key: "competitors", labelKey: "modules.competitors", to: "competitors", icon: Scale },
  { key: "financials", labelKey: "modules.financials", to: "financials", icon: Coins },
  { key: "compliance", labelKey: "modules.compliance", to: "requirements", icon: ShieldCheck },
  { key: "growth", labelKey: "modules.growthStrategy", to: "roadmap", icon: TrendingUp },
];

export function QuickAccessModules({ businessId }: { businessId: string }) {
  const { t } = useLocale();
  return (
    <section aria-label="Quick access business modules" className="overflow-hidden rounded-2xl border border-[#E2E8F0] bg-white shadow-2xs">
      <div className="grid grid-cols-2 divide-y divide-[#E2E8F0] sm:grid-cols-3 lg:grid-cols-6 lg:divide-x lg:divide-y-0">
        {MODULES.map((mod) => (
          <Link
            key={mod.key}
            to={`/app/b/${businessId}/${mod.to}`}
            className="group flex flex-col items-center justify-center gap-2.5 border-[#E2E8F0] px-3 py-4 text-center transition-colors duration-150 hover:bg-[#F5F7FA] focus-visible:outline-2 focus-visible:outline-inset focus-visible:outline-[#091A36] sm:py-5 [&:nth-child(odd)]:border-r sm:[&:nth-child(odd)]:border-r-0 lg:[&:nth-child(odd)]:border-r-0"
          >
            <mod.icon
              className="size-6 stroke-[1.75] text-[#091A36] transition-transform duration-150 group-hover:scale-105"
              aria-hidden="true"
            />
            <span className="text-[13px] font-medium leading-tight text-[#0F172A] sm:text-sm">
              {t(mod.labelKey)}
            </span>
          </Link>
        ))}
      </div>
    </section>
  );
}
