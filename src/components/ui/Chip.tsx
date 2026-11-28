import type { MouseEventHandler, ReactNode } from "react";

export default function Chip({
  selected = false,
  disabled = false,
  onClick,
  children,
}: {
  selected?: boolean;
  disabled?: boolean;
  onClick?: MouseEventHandler;
  children: ReactNode;
}) {
  const className = [
    // 30px on desktop, 44px tap target on touch screens
    "inline-flex items-center gap-1 shrink-0 min-h-[30px] pointer-coarse:min-h-11 px-[10px] py-[3px] rounded-2xl border text-[13px] font-bold whitespace-nowrap transition-colors",
    selected
      ? "bg-select border-select text-on-select"
      : "border-line bg-surface text-ink enabled:hover:border-muted",
    onClick ? "cursor-pointer" : "",
    disabled ? "opacity-50 cursor-not-allowed" : "",
  ]
    .filter(Boolean)
    .join(" ");
  return (
    <button type="button" className={className} disabled={disabled} onClick={onClick} aria-pressed={selected}>
      {children}
    </button>
  );
}
