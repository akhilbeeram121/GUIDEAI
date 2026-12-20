import { Sidebar } from "@/components/layout/Sidebar";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import type { NavigationSection } from "@/config/navigation";

interface MobileSidebarProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  businessId?: string;
  openSections: Record<NavigationSection["id"], boolean>;
  onToggleSection: (id: NavigationSection["id"]) => void;
}

export function MobileSidebar({
  open,
  onOpenChange,
  businessId,
  openSections,
  onToggleSection,
}: MobileSidebarProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        side="left"
        className="w-[248px] border-0 bg-[#102F73] p-0 md:hidden"
        aria-describedby={undefined}
      >
        <DialogTitle className="sr-only">Navigation</DialogTitle>
        <Sidebar
          businessId={businessId}
          mobile
          openSections={openSections}
          onToggleSection={onToggleSection}
          onNavigate={() => onOpenChange(false)}
        />
      </DialogContent>
    </Dialog>
  );
}
