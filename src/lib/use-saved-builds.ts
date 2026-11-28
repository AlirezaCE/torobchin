"use client";

// Browser store for saved builds (localStorage). Every storage access is
// wrapped in try/catch: in private mode or with blocked site data the feature
// degrades silently (useSavedBuildsAvailable() -> false, the button hides).
// useSyncExternalStore with an empty server snapshot = no hydration mismatch;
// the `storage` event keeps other tabs in sync.
import { useSyncExternalStore } from "react";
import {
  SAVED_BUILDS_KEY,
  addSaved,
  parseSaved,
  removeSaved,
  serializeSaved,
  type SavedBuild,
} from "@/lib/saved-builds";

const EMPTY: SavedBuild[] = [];
const listeners = new Set<() => void>();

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

function getSnapshot(): SavedBuild[] {
  const raw = readRaw();
  if (raw !== cachedRaw) {
    cachedRaw = raw;
    cachedList = raw ? parseSaved(raw) : EMPTY;
  }
  return cachedList;
}

const getServerSnapshot = (): SavedBuild[] => EMPTY;

function emit(): void {
  for (const l of listeners) l();
}

function onStorage(e: StorageEvent): void {
  // e.key === null: another tab cleared the whole storage
  if (e.key === null || e.key === SAVED_BUILDS_KEY) emit();
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  if (listeners.size === 1) window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(listener);
    if (listeners.size === 0) window.removeEventListener("storage", onStorage);
  };
}

function write(list: SavedBuild[]): boolean {
  try {
    window.localStorage.setItem(SAVED_BUILDS_KEY, serializeSaved(list));
  } catch {
    return false; // quota / private mode: keep the old list
  }
  emit();
  return true;
}

/** Saved builds, newest first. [] on the server and during hydration. */
export function useSavedBuilds(): SavedBuild[] {
  return useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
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
  return write(addSaved(getSnapshot(), build));
}

export function deleteSavedBuild(id: string): boolean {
  return write(removeSaved(getSnapshot(), id));
}
