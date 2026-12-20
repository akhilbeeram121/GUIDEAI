import { ArrowRight, CircleAlert, Info } from "lucide-react";
import { Link } from "react-router";

interface ProfileConfirmationBannerProps {
  businessId: string;
  confirmedRevision?: number;
  hasUnconfirmedChanges?: boolean;
}

export function ProfileConfirmationBanner({
  businessId,
  confirmedRevision,
  hasUnconfirmedChanges,
}: ProfileConfirmationBannerProps) {
  if (!confirmedRevision) {
    return (
      <div
        role="alert"
        className="flex flex-col gap-3 rounded-[12px] border border-[#F6C98A] bg-[#FFFAF0] px-5 py-4 sm:flex-row sm:items-center sm:justify-between"
      >
        <div className="flex items-center gap-3 text-[#7C2D12]">
          <CircleAlert className="size-5 shrink-0 text-[#D97706]" aria-hidden="true" />
          <p className="text-[14px] font-medium">Confirm your business profile before running analysis.</p>
        </div>
        <Link
          to={`/app/b/${businessId}/profile`}
          className="inline-flex h-9 shrink-0 items-center justify-center gap-1.5 rounded-[8px] border border-[#F6C98A] bg-white px-3.5 text-[13px] font-semibold text-[#7C2D12] transition-colors hover:bg-[#FEF3C7]/50 focus-visible:outline-2 focus-visible:outline-[#155EEF]"
        >
          <span>Review profile</span>
          <ArrowRight className="size-3.5" aria-hidden="true" />
        </Link>
      </div>
    );
  }

  if (hasUnconfirmedChanges) {
    return (
      <div
        role="status"
        className="flex flex-col gap-3 rounded-[12px] border border-[#C8DCFF] bg-[#F8FBFF] px-5 py-3.5 sm:flex-row sm:items-center sm:justify-between"
      >
        <div className="flex items-center gap-3 text-[#0B1B45]">
          <Info className="size-4 shrink-0 text-[#155EEF]" aria-hidden="true" />
          <p className="text-[13px] text-[#475467]">
            This run will use confirmed profile v{confirmedRevision}. Confirm your latest edits on the profile page to include them.
          </p>
        </div>
        <Link
          to={`/app/b/${businessId}/profile`}
          className="inline-flex shrink-0 items-center gap-1 text-[13px] font-semibold text-[#155EEF] hover:underline"
        >
          <span>Review profile</span>
          <ArrowRight className="size-3.5" aria-hidden="true" />
        </Link>
      </div>
    );
  }

  return null;
}
