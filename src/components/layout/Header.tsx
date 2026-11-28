"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Menu, X } from "lucide-react";
import Container from "./Container";
import ThemeToggle from "./ThemeToggle";
import { faNav } from "@/lib/fa/common";
import { NAV_LINKS as LINKS, SAVED_HREF, isNavActive as isActive } from "@/lib/nav";
import { toFaDigits } from "@/lib/format";
import { useSavedBuilds } from "@/lib/use-saved-builds";

export default function Header() {
  const [open, setOpen] = useState(false);
  const pathname = usePathname() ?? "/";
  const savedCount = useSavedBuilds().length; // 0 on the server -> no badge, no mismatch
  const label = (l: { label: string; href: string }) =>
    l.href === SAVED_HREF && savedCount > 0 ? (
      <>
        {l.label}
        <span
          aria-hidden="true"
          className="ms-1.5 inline-flex items-center justify-center min-w-5 h-5 px-1 rounded-full bg-brand-fill text-white text-[13px] font-bold leading-none"
        >
          {toFaDigits(savedCount)}
        </span>
        <span className="sr-only"> ({faNav.savedCount(toFaDigits(savedCount))})</span>
      </>
    ) : (
      l.label
    );
  const linkClass = (href: string): string =>
    `inline-flex items-center pointer-coarse:min-h-11 ${isActive(href, pathname) ? "text-sm text-brand font-bold" : "text-sm text-ink hover:text-brand"}`;
  return (
    <header className="print:hidden bg-surface border-b border-divider">
      <Container>
        <div className="flex items-center justify-between h-14">
          <Link href="/" className="flex items-center gap-2">
            <svg viewBox="0 0 48 48" className="w-7 h-7" aria-hidden="true">
              <path
                d="M5 20V36Q5 42 11 42H37Q43 42 43 36V20"
                fill="none"
                stroke="var(--color-ink)"
                strokeWidth="4"
                strokeLinecap="round"
              />
              <g fill="var(--color-brand)">
                <rect x="9" y="12.5" width="5.5" height="27" rx="2.75" />
                <rect x="18.5" y="21.5" width="5.5" height="18" rx="2.75" />
                <rect x="28" y="29.5" width="5.5" height="10" rx="2.75" />
                <circle cx="20" cy="5.5" r="2.75" />
              </g>
            </svg>
            <span className="text-2xl font-bold text-ink">ترب<span className="text-brand">&zwnj;چین</span></span>
          </Link>
          <nav className="hidden md:flex items-center gap-6" aria-label={faNav.menu}>
            {LINKS.map((l) => (
              <Link
                key={l.href}
                href={l.href}
                className={linkClass(l.href)}
                aria-current={isActive(l.href, pathname) ? "page" : undefined}
              >
                {label(l)}
              </Link>
            ))}
          </nav>
          <div className="flex items-center gap-1 -me-2 md:me-0">
            <ThemeToggle />
            <button
              type="button"
              className="md:hidden flex items-center justify-center w-11 h-11 text-ink"
              aria-label={faNav.menu}
              aria-expanded={open}
              aria-controls="mobile-nav"
              onClick={() => setOpen((v) => !v)}
            >
              {open ? <X size={20} aria-hidden="true" /> : <Menu size={20} aria-hidden="true" />}
            </button>
          </div>
        </div>
        {open && (
          <nav id="mobile-nav" className="md:hidden pb-3 flex flex-col gap-1" aria-label={faNav.menu}>
            {LINKS.map((l) => (
              <Link
                key={l.href}
                href={l.href}
                className={linkClass(l.href)}
                aria-current={isActive(l.href, pathname) ? "page" : undefined}
                onClick={() => setOpen(false)}
              >
                {label(l)}
              </Link>
            ))}
          </nav>
        )}
      </Container>
    </header>
  );
}
