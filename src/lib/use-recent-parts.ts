"use client";

import { createLocalStore } from "@/lib/local-store";
import { RECENT_PARTS_KEY, parseRecent, recordIntoRaw, type RecentPart } from "@/lib/recent-parts";

const EMPTY: RecentPart[] = [];
const store = createLocalStore<RecentPart[]>(RECENT_PARTS_KEY, (raw) => parseRecent(raw), EMPTY);

/** Recently viewed parts, newest first. [] on the server and during hydration. */
export const useRecentParts = store.useValue;

export function recordRecentPart(part: RecentPart): boolean {
  return store.write((raw) => recordIntoRaw(raw, part));
}

export function clearRecentParts(): boolean {
  return store.write(() => null);
}
