// Plain-text version of a build for «کپی لیست قطعات» and the share sheet.
// Pure: no window access (the caller passes the absolute link).
import { faBuild } from "@/lib/fa/build";
import { faCategories } from "@/lib/fa/common";
import { formatToman } from "@/lib/format";

export type ShareablePart = { category: string; name: string; offerTitle?: string | null; priceToman: number };

/** The shop's listing title when known, else the product name. */
function nameOf(p: ShareablePart): string {
  const t = p.offerTitle?.trim();
  return t ? t : p.name;
}

/** One line per part «دسته: نام — قیمت», the total, then the link:
 *
 *   سیستم «به‌صرفه‌ترین» — ترب‌چین
 *
 *   پردازنده: Core i5 … — ۸٫۵۰۰٫۰۰۰ تومان
 *   …
 *
 *   جمع کل: ۱۰۰٫۰۰۰٫۰۰۰ تومان
 *   لینک: https://…
 */
export function partsListText({
  title,
  parts,
  totalToman,
  url,
}: {
  title: string;
  parts: ShareablePart[];
  totalToman: number;
  url: string | null;
}): string {
  const a = faBuild.actions;
  const lines = [
    a.textHeading(title),
    "",
    ...parts.map((p) => a.textLine(faCategories[p.category] ?? p.category, nameOf(p), formatToman(p.priceToman))),
    "",
    a.textTotal(formatToman(totalToman)),
  ];
  if (url) lines.push(a.textLink(url));
  return lines.join("\n");
}
