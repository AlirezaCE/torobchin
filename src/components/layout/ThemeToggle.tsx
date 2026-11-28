"use client";

import { useEffect } from "react";
import { Moon, Sun } from "lucide-react";
import { faTheme } from "@/lib/fa/common";
import { THEME_KEY } from "@/lib/theme";

/** header / browser-chrome colours per theme (= --color-surface) */
const THEME_COLOR = { light: "#ffffff", dark: "#111a2b" } as const;

function effectiveTheme(): "light" | "dark" {
  const set = document.documentElement.dataset.theme;
  if (set === "light" || set === "dark") return set;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function syncThemeColor(theme: "light" | "dark" | null): void {
  // an explicit choice wins over the media-specific <meta name="theme-color"> pair
  document.querySelectorAll('meta[name="theme-color"]').forEach((m) => {
    if (theme) m.setAttribute("content", THEME_COLOR[theme]);
  });
}

/** Two-state light / dark switch. It starts from the system value (nothing is
 *  stored until the user clicks) and then remembers the choice. The icon is
 *  chosen by CSS (.theme-icon-*), so the server HTML never mismatches. */
export default function ThemeToggle() {
  useEffect(() => {
    const set = document.documentElement.dataset.theme;
    if (set === "light" || set === "dark") syncThemeColor(set);
  }, []);

  const toggle = (): void => {
    const next = effectiveTheme() === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    syncThemeColor(next);
    try {
      localStorage.setItem(THEME_KEY, next);
    } catch {
      // storage blocked (private mode): the choice lasts until reload
    }
  };

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={faTheme.toggle}
      title={faTheme.toggle}
      className="flex items-center justify-center w-9 h-9 pointer-coarse:w-11 pointer-coarse:h-11 rounded-lg text-muted hover:bg-hover hover:text-ink"
    >
      <Moon size={18} className="theme-icon-moon" aria-hidden="true" />
      <Sun size={18} className="theme-icon-sun" aria-hidden="true" />
    </button>
  );
}
