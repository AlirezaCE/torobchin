import { faNav } from "@/lib/fa/common";

/** Per-browser saved builds; the header shows a count badge on this link. */
export const SAVED_HREF = "/saved";

/** Main navigation, shared by the header and the footer. */
export const NAV_LINKS: readonly { label: string; href: string }[] = [
  { label: faNav.build, href: "/" },
  { label: faNav.upgrade, href: "/upgrade" },
  { label: faNav.parts, href: "/parts/gpu" },
  { label: faNav.saved, href: SAVED_HREF },
  { label: faNav.about, href: "/about" },
];

/** Is this menu item the current section? /build belongs to «اسمبل سیستم»,
 *  every /parts/* and /part/* page to «قطعات». */
export function isNavActive(href: string, pathname: string): boolean {
  if (href === "/") return pathname === "/" || pathname.startsWith("/build");
  if (href.startsWith("/parts")) return pathname.startsWith("/parts") || pathname.startsWith("/part/");
  return pathname === href || pathname.startsWith(`${href}/`);
}
