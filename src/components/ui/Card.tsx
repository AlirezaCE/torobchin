import type { ReactNode } from "react";

export default function Card({
  large = false,
  className = "",
  children,
}: {
  large?: boolean;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div className={`bg-surface rounded-lg ${large ? "p-6" : "p-4"} ${className}`}>{children}</div>
  );
}
