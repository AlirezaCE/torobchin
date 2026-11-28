import type { ReactNode } from "react";

export default function SectionTitle({ children, id }: { children: ReactNode; id?: string }) {
  return (
    <h2 id={id} className="text-base font-bold text-ink mb-3">
      {children}
    </h2>
  );
}
