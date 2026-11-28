"use client";

import { useEffect, useRef, useState, useSyncExternalStore, type KeyboardEvent } from "react";
import { ChevronDown, Link2 } from "lucide-react";
import Button from "@/components/ui/Button";
import { copyText } from "@/lib/clipboard";
import { faBuild } from "@/lib/fa/build";
import { partsListText, type ShareablePart } from "@/lib/share-text";

export type ActionsCard = { title: string; parts: ShareablePart[]; totalToman: number };

const noopSubscribe = () => () => {};
/** navigator.share exists (phones, some desktops). false on the server and
 *  during hydration, so the menu markup never differs between the two. */
function useCanShare(): boolean {
  return useSyncExternalStore(
    noopSubscribe,
    () => typeof navigator !== "undefined" && typeof navigator.share === "function",
    () => false,
  );
}

type Status = "idle" | "copied" | "partsCopied" | "failed";

const ITEM =
  "w-full text-start px-3 min-h-9 pointer-coarse:min-h-11 rounded text-sm text-ink hover:bg-hover focus-visible:bg-hover";

/** The actions of the selected system: «کپی لینک این سیستم» (always visible) and
 *  a «بیشتر» menu with «کپی لیست قطعات», «اشتراک‌گذاری» (only where the browser
 *  has navigator.share) and «چاپ». A disclosure menu: Esc closes and refocuses the
 *  trigger, arrows move between items, a click/tap elsewhere closes it. Results
 *  are announced in a live region that is always in the DOM. `href` = the path
 *  that reopens this exact system (defaults to the page URL). */
export default function BuildActions({ href, card }: { href?: string | null; card: ActionsCard | null }) {
  const [status, setStatus] = useState<Status>("idle");
  const [open, setOpen] = useState(false);
  const canShare = useCanShare();
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLDivElement>(null);
  const menu = useRef<HTMLDivElement>(null);

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );

  // a press outside the widget closes the menu
  useEffect(() => {
    if (!open) return;
    const onDown = (e: PointerEvent): void => {
      if (root.current && !root.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", onDown);
    return () => document.removeEventListener("pointerdown", onDown);
  }, [open]);

  const show = (next: Exclude<Status, "idle">): void => {
    setStatus(next);
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setStatus("idle"), next === "failed" ? 5000 : 2000);
  };

  const link = (): string => (href ? new URL(href, window.location.origin).href : window.location.href);

  const closeMenu = (refocus: boolean): void => {
    setOpen(false);
    if (refocus) trigger.current?.querySelector<HTMLElement>("button")?.focus();
  };

  const copyLink = (): void => {
    void copyText(link()).then((ok) => show(ok ? "copied" : "failed"));
  };

  const copyParts = (): void => {
    closeMenu(true);
    if (!card) return;
    void copyText(partsListText({ ...card, url: link() })).then((ok) => show(ok ? "partsCopied" : "failed"));
  };

  const share = (): void => {
    closeMenu(true);
    if (!card) return;
    const url = link();
    const title = faBuild.actions.shareTitle(card.title);
    navigator.share({ title, url }).catch((err: unknown) => {
      // the user dismissed the sheet: nothing to do; anything else -> copy the link
      if (err instanceof DOMException && err.name === "AbortError") return;
      void copyText(url).then((ok) => show(ok ? "copied" : "failed"));
    });
  };

  const print = (): void => {
    closeMenu(false);
    setTimeout(() => window.print(), 0);
  };

  const onMenuKey = (e: KeyboardEvent<HTMLDivElement>): void => {
    const items = [...(menu.current?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])];
    const i = items.indexOf(document.activeElement as HTMLElement);
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      closeMenu(true);
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      items[(i + 1) % items.length]?.focus();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      items[(i - 1 + items.length) % items.length]?.focus();
    } else if (e.key === "Home") {
      e.preventDefault();
      items[0]?.focus();
    } else if (e.key === "End") {
      e.preventDefault();
      items[items.length - 1]?.focus();
    } else if (e.key === "Tab") {
      setOpen(false);
    }
  };

  const openMenu = (): void => {
    setOpen(true);
    requestAnimationFrame(() => menu.current?.querySelector<HTMLElement>('[role="menuitem"]')?.focus());
  };

  const message =
    status === "copied"
      ? faBuild.copied
      : status === "partsCopied"
        ? faBuild.actions.partsCopied
        : status === "failed"
          ? faBuild.copyFailed
          : "";

  return (
    <div ref={root} className="print:hidden flex flex-wrap items-center gap-2">
      <Button variant="neutral" onClick={copyLink}>
        <span className="flex items-center gap-1.5">
          <Link2 size={16} aria-hidden="true" />
          {faBuild.copyLink}
        </span>
      </Button>
      {card && (
        <div className="relative" ref={trigger}>
          <Button
            variant="neutral"
            expanded={open}
            menu
            ariaLabel={faBuild.actions.moreAria}
            onClick={() => (open ? closeMenu(false) : openMenu())}
          >
            <span className="flex items-center gap-1">
              {faBuild.actions.more}
              <ChevronDown size={14} aria-hidden="true" />
            </span>
          </Button>
          {open && (
            <div
              ref={menu}
              role="menu"
              aria-label={faBuild.actions.moreAria}
              onKeyDown={onMenuKey}
              className="absolute end-0 top-full mt-1 z-20 min-w-48 bg-surface border border-line rounded-lg p-1 flex flex-col shadow-lg"
            >
              <button type="button" role="menuitem" className={ITEM} onClick={copyParts}>
                {faBuild.actions.copyParts}
              </button>
              {canShare && (
                <button type="button" role="menuitem" className={ITEM} onClick={share}>
                  {faBuild.actions.share}
                </button>
              )}
              <button type="button" role="menuitem" className={ITEM} onClick={print}>
                {faBuild.actions.print}
              </button>
            </div>
          )}
        </div>
      )}
      <span role="status" className={`text-[13px] font-bold ${status === "failed" ? "text-danger-ink" : "text-ok-ink"}`}>
        {message}
      </span>
    </div>
  );
}
