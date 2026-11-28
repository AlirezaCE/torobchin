import type { MouseEventHandler, ReactNode } from "react";
import Link from "next/link";

// Colour roles: red = actions (and links); selection is neutral (see Chip).
//   primary  = the ONE solid red main action of a screen region.
//   solid-sm = compact solid action in lists («خرید»).
//   outline  = compact secondary red action; hollow = bordered red toggle.
//   neutral  = bordered grey action; ghost = quiet text action («تعویض»).
export type ButtonVariant = "primary" | "solid-sm" | "hollow" | "outline" | "neutral" | "ghost" | "ai";

// pointer-coarse: 44px tap targets on touch screens without bloating desktop.
// base = shape, color = resting look, hover = hover look (only when usable),
// off = look while disabled / inactive. Disabled and inactive buttons get no
// hover class at all, so they never react to the pointer.
const VARIANT: Record<ButtonVariant, { base: string; color: string; hover: string; off: string }> = {
  primary: {
    base: "h-10 pointer-coarse:h-11 px-4 rounded-lg text-sm font-bold",
    color: "text-white bg-brand-fill",
    hover: "hover:bg-brand-fill-hover",
    off: "bg-subtle text-muted",
  },
  "solid-sm": {
    base: "h-8 pointer-coarse:h-11 px-3 rounded text-[13px] font-bold",
    color: "text-white bg-brand-fill",
    hover: "hover:bg-brand-fill-hover",
    off: "bg-subtle text-muted",
  },
  hollow: {
    base: "h-8 pointer-coarse:h-11 px-4 rounded text-sm font-bold",
    color: "text-brand bg-surface border border-brand",
    hover: "hover:bg-brand-fill hover:border-brand-fill hover:text-white",
    off: "bg-surface text-disabled border border-disabled",
  },
  outline: {
    base: "h-8 pointer-coarse:h-11 px-3 rounded text-[13px] font-bold transition-colors",
    color: "text-brand bg-transparent border border-brand/45",
    hover: "hover:border-brand hover:bg-brand/5",
    off: "text-disabled border border-disabled",
  },
  neutral: {
    base: "h-8 pointer-coarse:h-11 px-4 rounded text-sm",
    // a pressed toggle is a selection: neutral select colours, not red
    color:
      "text-ink bg-surface border border-line aria-pressed:bg-select aria-pressed:text-on-select aria-pressed:border-select",
    hover: "hover:bg-hover aria-pressed:hover:bg-select",
    off: "bg-surface text-disabled border border-disabled",
  },
  ghost: {
    base: "h-8 pointer-coarse:h-11 px-2.5 rounded text-[13px] font-bold gap-1",
    color: "text-ink bg-transparent",
    hover: "hover:bg-subtle",
    off: "text-disabled",
  },
  ai: {
    base: "w-8 h-8 pointer-coarse:w-11 pointer-coarse:h-11 rounded-full",
    color: "text-on-ai bg-[linear-gradient(90deg,var(--color-ai),var(--color-ai-2))]",
    hover: "",
    off: "bg-subtle text-muted",
  },
};

type ButtonProps = {
  variant?: ButtonVariant;
  href?: string;
  external?: boolean;
  disabled?: boolean;
  /** looks inactive (muted) but stays clickable: for «not ready yet» actions
   *  whose click explains what is missing. Sets aria-disabled. */
  inactive?: boolean;
  fullWidth?: boolean;
  onClick?: MouseEventHandler;
  /** accessible name when the visible text alone is ambiguous (e.g. many «خرید» buttons) */
  ariaLabel?: string;
  /** toggle buttons only: sets aria-pressed */
  pressed?: boolean;
  /** menu / disclosure triggers: sets aria-expanded (+ aria-haspopup="menu" when `menu`) */
  expanded?: boolean;
  menu?: boolean;
  type?: "button" | "submit";
  children: ReactNode;
};

export default function Button({
  variant = "neutral",
  href,
  external = false,
  disabled = false,
  inactive = false,
  fullWidth = false,
  onClick,
  ariaLabel,
  pressed,
  expanded,
  menu = false,
  type = "button",
  children,
}: ButtonProps) {
  const v = VARIANT[variant];
  const off = disabled || inactive;
  const className = [
    "inline-flex items-center justify-center",
    v.base,
    off ? v.off : `${v.color} ${v.hover}`,
    disabled ? "cursor-not-allowed" : "",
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
    <button
      type={type}
      className={className}
      disabled={disabled}
      aria-disabled={inactive && !disabled ? true : undefined}
      onClick={onClick}
      aria-label={ariaLabel}
      aria-pressed={pressed}
      aria-expanded={expanded}
      aria-haspopup={menu ? "menu" : undefined}
    >
      {children}
    </button>
  );
}
