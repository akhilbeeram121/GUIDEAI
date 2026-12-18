import { cn } from "@/lib/format";

export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" className={cn("size-8", className)} aria-hidden="true">
      <rect width="64" height="64" rx="16" fill="#0A3D91" />
      <path d="M42 22.5A13 13 0 1 0 45 34H32" fill="none" stroke="#fff" strokeWidth="6" strokeLinecap="round" />
      <circle cx="46" cy="18" r="5" fill="#FF8A00" />
    </svg>
  );
}

export function Logo({ className, light }: { className?: string; light?: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-2", className)}>
      <LogoMark />
      {/* text-xl bold is "large text" (3:1), so brand orange stays legible on navy; light backgrounds use the text-safe orange. */}
      <span className={cn("text-xl font-bold tracking-tight", light ? "text-white" : "text-navy")}>
        Guid<span className={light ? "text-orange" : "text-orange-text"}>AI</span>
      </span>
    </span>
  );
}
