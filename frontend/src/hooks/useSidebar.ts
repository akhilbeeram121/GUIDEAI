import { useCallback, useEffect, useState } from "react";

import { getActiveSectionFromPath, type NavigationSection } from "@/config/navigation";

const COLLAPSED_STORAGE_KEY = "guidai.sidebar.collapsed";

function getInitialCollapsed(): boolean {
  if (typeof window === "undefined") return false;
  try {
    const saved = window.localStorage.getItem(COLLAPSED_STORAGE_KEY);
    if (saved === "true") return true;
    if (saved === "false") return false;
  } catch {
    /* ignore storage errors */
  }
  return window.innerWidth >= 768 && window.innerWidth < 1200;
}

export function useSidebar(pathname: string) {
  const [collapsed, setCollapsed] = useState<boolean>(getInitialCollapsed);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [openSections, setOpenSections] = useState<Record<NavigationSection["id"], boolean>>({
    workspace: true,
    intelligence: true,
    execution: true,
  });

  const toggleCollapsed = useCallback(() => {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem(COLLAPSED_STORAGE_KEY, String(next));
      } catch {
        /* ignore storage errors */
      }
      return next;
    });
  }, []);

  const toggleSection = useCallback((id: NavigationSection["id"]) => {
    setOpenSections((prev) => ({ ...prev, [id]: !prev[id] }));
  }, []);

  useEffect(() => {
    const activeSection = getActiveSectionFromPath(pathname);
    if (activeSection) {
      setOpenSections((prev) => (prev[activeSection] ? prev : { ...prev, [activeSection]: true }));
    }
    setMobileOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!mobileOpen) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMobileOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [mobileOpen]);

  return {
    collapsed,
    toggleCollapsed,
    mobileOpen,
    setMobileOpen,
    openSections,
    toggleSection,
  };
}
