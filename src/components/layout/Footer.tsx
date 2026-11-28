import Link from "next/link";
import Container from "./Container";
import { faFooter, faNav } from "@/lib/fa/common";
import { NAV_LINKS } from "@/lib/nav";

export default function Footer() {
  return (
    <footer className="print:hidden bg-surface border-t border-divider mt-12 py-6">
      <Container>
        <div className="flex flex-col md:flex-row md:items-center gap-3 md:gap-6">
          <p className="text-[13px] text-muted leading-6 md:flex-1">{faFooter.disclaimer}</p>
          <nav className="flex flex-wrap items-center gap-x-4 gap-y-1" aria-label={faNav.menu}>
            {NAV_LINKS.map((l) => (
              <Link
                key={l.href}
                href={l.href}
                className="inline-flex items-center pointer-coarse:min-h-11 text-[13px] text-muted hover:text-ink"
              >
                {l.label}
              </Link>
            ))}
          </nav>
        </div>
      </Container>
    </footer>
  );
}
