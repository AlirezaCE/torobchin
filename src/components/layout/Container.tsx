import type { ReactNode } from "react";

export default function Container({ children }: { children: ReactNode }) {
  return <div className="max-w-[1200px] mx-auto px-4 md:px-10">{children}</div>;
}
