import type { ReactNode } from "react";

export default function SectionTitle({ children }: { children: ReactNode }) {
  return <h2 className="text-base font-bold text-ink mb-3">{children}</h2>;
}
