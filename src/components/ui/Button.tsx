import type { MouseEventHandler, ReactNode } from "react";
import Link from "next/link";

// primary = the ONE filled red main action of a screen region.
// outline = compact secondary action in lists (buy links); never filled.
export type ButtonVariant = "primary" | "hollow" | "outline" | "neutral" | "ai";

// pointer-coarse: 44px tap targets on touch screens without bloating desktop.
const VARIANT: Record<ButtonVariant, string> = {
  primary:
    "h-10 pointer-coarse:h-11 px-4 rounded-lg text-sm font-bold text-white bg-[linear-gradient(180deg,var(--color-brand-light),var(--color-brand))] hover:brightness-95",
  hollow:
    "h-8 pointer-coarse:h-11 px-4 rounded text-sm font-bold text-brand bg-surface border border-brand hover:bg-brand hover:text-white",
  outline:
    "h-8 pointer-coarse:h-11 px-3 rounded text-[13px] font-bold text-brand bg-transparent border border-brand/45 hover:border-brand hover:bg-brand/5 transition-colors",
  neutral:
    "h-8 pointer-coarse:h-11 px-4 rounded text-sm text-ink bg-surface border border-line hover:bg-hover",
  ai: "w-8 h-8 pointer-coarse:w-11 pointer-coarse:h-11 rounded-full text-white bg-[linear-gradient(90deg,var(--color-ai),var(--color-ai-2))]",
};

const DISABLED: Record<ButtonVariant, string> = {
  primary: "bg-subtle text-muted cursor-not-allowed bg-none",
  hollow: "text-disabled border-disabled cursor-not-allowed",
  outline: "text-disabled border-disabled cursor-not-allowed",
  neutral: "text-disabled border-disabled cursor-not-allowed",
  ai: "bg-subtle text-muted cursor-not-allowed bg-none",
};

type ButtonProps = {
  variant?: ButtonVariant;
  href?: string;
  external?: boolean;
  disabled?: boolean;
  fullWidth?: boolean;
  onClick?: MouseEventHandler;
  /** accessible name when the visible text alone is ambiguous (e.g. many «خرید» buttons) */
  ariaLabel?: string;
  /** toggle buttons only: sets aria-pressed */
  pressed?: boolean;
  type?: "button" | "submit";
  children: ReactNode;
};

export default function Button({
  variant = "neutral",
  href,
  external = false,
  disabled = false,
  fullWidth = false,
  onClick,
  ariaLabel,
  pressed,
  type = "button",
  children,
}: ButtonProps) {
  const className = [
    "inline-flex items-center justify-center",
    VARIANT[variant],
    disabled ? DISABLED[variant] : "",
    fullWidth ? "w-full" : "",
  ]
    .filter(Boolean)
    .join(" ");
  if (href && !disabled) {
    if (external) {
      return (
        <a href={href} className={className} aria-label={ariaLabel} target="_blank" rel="nofollow noopener noreferrer">
          {children}
        </a>
      );
    }
    return (
      <Link href={href} className={className} aria-label={ariaLabel}>
        {children}
      </Link>
    );
  }
  return (
    <button type={type} className={className} disabled={disabled} onClick={onClick} aria-label={ariaLabel} aria-pressed={pressed}>
      {children}
    </button>
  );
}
