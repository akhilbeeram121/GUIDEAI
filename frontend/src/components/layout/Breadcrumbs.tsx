import { useLocation } from "react-router";

import { getBreadcrumbs } from "@/config/navigation";

export function Breadcrumbs() {
  const { pathname } = useLocation();
  const { group, page } = getBreadcrumbs(pathname);

  return (
    <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-2 text-sm">
      <span className="truncate text-[#667085]">{group}</span>
      <span className="text-[#667085]" aria-hidden="true">
        /
      </span>
      <span className="truncate font-semibold text-[#101828]">{page}</span>
    </nav>
  );
}
