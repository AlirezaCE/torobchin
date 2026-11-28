"use client";

// Browser store for saved builds (localStorage). Every storage access is
// wrapped in try/catch: in private mode or with blocked site data the feature
// degrades silently (useSavedBuildsAvailable() -> false, the button hides).
// useSyncExternalStore with an empty server snapshot = no hydration mismatch;
// the `storage` event keeps other tabs in sync.
import { useSyncExternalStore } from "react";
import {
  SAVED_BUILDS_KEY,
  parseSaved,
  removeFromRaw,
  saveIntoRaw,
  type SavedBuild,
} from "@/lib/saved-builds";

const EMPTY: SavedBuild[] = [];
const listeners = new Set<() => void>();

// getSnapshot runs on every render/store check of every subscriber (Header,
// each SaveBuildButton): it must not touch localStorage or JSON.parse each
// time. The parsed list is cached and dropped only in emit() (our own writes),
// on the `storage` event (other tabs) and when the first subscriber attaches
// (nothing was listening in between).
let cacheFresh = false;
let cachedRaw: string | null = null;
let cachedList: SavedBuild[] = EMPTY;
let available: boolean | null = null;

function readRaw(): string | null {
  try {
    return window.localStorage.getItem(SAVED_BUILDS_KEY);
  } catch {
    return null;
  }
}

function isAvailable(): boolean {
  if (available !== null) return available;
  try {
    const probe = `${SAVED_BUILDS_KEY}.probe`;
    window.localStorage.setItem(probe, "1");
    window.localStorage.removeItem(probe);
    available = true;
  } catch {
    available = false;
  }
  return available;
}

export function getSavedBuildsSnapshot(): SavedBuild[] {
  if (cacheFresh) return cachedList;
  const raw = readRaw();
  if (raw !== cachedRaw) {
    cachedRaw = raw;
    cachedList = raw ? parseSaved(raw) : EMPTY;
  }
  cacheFresh = true;
  return cachedList;
}

const getServerSnapshot = (): SavedBuild[] => EMPTY;

function emit(): void {
  cacheFresh = false;
  for (const l of listeners) l();
}

function onStorage(e: StorageEvent): void {
  // e.key === null: another tab cleared the whole storage
  if (e.key === null || e.key === SAVED_BUILDS_KEY) emit();
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  if (listeners.size === 1) {
    cacheFresh = false; // storage may have changed while nobody listened
    window.addEventListener("storage", onStorage);
  }
  return () => {
    listeners.delete(listener);
    if (listeners.size === 0) window.removeEventListener("storage", onStorage);
  };
}

/** Read-modify-write on the raw stored JSON (fresh read, never the cache). */
function write(update: (raw: string | null) => string): boolean {
  try {
    window.localStorage.setItem(SAVED_BUILDS_KEY, update(readRaw()));
  } catch {
    return false; // quota / private mode: keep the old list
  }
  emit();
  return true;
}

/** Saved builds, newest first. [] on the server and during hydration. */
export function useSavedBuilds(): SavedBuild[] {
  return useSyncExternalStore(subscribe, getSavedBuildsSnapshot, getServerSnapshot);
}

const noopSubscribe = () => () => {};

/** false on the server, during hydration, and when storage is blocked. */
export function useSavedBuildsAvailable(): boolean {
  return useSyncExternalStore(noopSubscribe, isAvailable, () => false);
}

/** true once hydrated in the browser (lets pages show a skeleton instead of a
 *  flash of the empty state). */
export function useHydrated(): boolean {
  return useSyncExternalStore(
    noopSubscribe,
    () => true,
    () => false,
  );
}

export function saveBuild(build: SavedBuild): boolean {
  return write((raw) => saveIntoRaw(raw, build));
}

export function deleteSavedBuild(id: string): boolean {
  return write((raw) => removeFromRaw(raw, id));
}
