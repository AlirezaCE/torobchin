import type { ReactNode } from "react";

export type BadgeVariant =
  | "neutral"
  | "value"
  | "best"
  | "stretch"
  | "target"
  | "custom"
  | "warranty"
  | "estimated"
  | "cheapest"
  | "danger";

const VARIANT: Record<BadgeVariant, string> = {
  neutral: "bg-subtle text-ink",
  value: "bg-ok-bg text-ok-ink",
  best: "bg-action-bg text-action-ink",
  stretch: "bg-warn-bg text-warn-ink",
  target: "bg-ai-bg text-ai-ink",
  custom: "bg-surface text-ink border border-line",
  warranty: "bg-guarantee-bg text-guarantee-ink",
  estimated: "bg-warn-bg text-warn-ink",
  cheapest: "bg-ok-bg text-ok-ink",
  danger: "bg-danger-bg text-danger-ink",
};

export default function Badge({
  variant = "neutral",
  children,
}: {
  variant?: BadgeVariant;
  children: ReactNode;
}) {
  return (
    <span className={`inline-flex items-center min-h-6 px-2 py-0.5 rounded-2xl text-[13px] leading-5 ${VARIANT[variant]}`}>
      {children}
    </span>
  );
}
