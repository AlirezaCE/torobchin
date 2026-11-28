import Link from "next/link";
import { faNav } from "@/lib/fa/common";

export type Crumb = { label: string; href?: string };

export default function Breadcrumbs({ items }: { items: Crumb[] }) {
  return (
    <nav aria-label={faNav.breadcrumb} className="print:hidden">
      <ol className="flex flex-wrap items-center py-[14px] text-[13px]">
        {items.map((item, i) => (
          <li key={`${item.label}-${i}`} className="flex items-center">
            {/* RTL: the trail runs right to left, so the separator points left */}
            {i > 0 && <span className="px-2 text-muted" aria-hidden="true">‹</span>}
            {item.href ? (
              <Link href={item.href} className="text-muted hover:text-ink">{item.label}</Link>
            ) : (
              <span className="text-muted" aria-current="page">{item.label}</span>
            )}
          </li>
        ))}
      </ol>
    </nav>
  );
}
