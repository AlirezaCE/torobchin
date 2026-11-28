"use client";

// A localStorage-backed store for useSyncExternalStore, same pattern as
// use-saved-builds.ts: every storage access in try/catch (private mode /
// blocked site data = quiet no-op), an EMPTY server snapshot (no hydration
// mismatch), the parsed value cached so getSnapshot never re-parses, and the
// `storage` event keeps other tabs in sync.
import { useSyncExternalStore } from "react";

export type LocalStore<T> = {
  /** current value; `empty` on the server and during hydration */
  useValue: () => T;
  getSnapshot: () => T;
  /** read-modify-write on the RAW string (fresh read, never the cache);
   *  `update` returns the new raw value, or null to remove the key. false = failed */
  write: (update: (raw: string | null) => string | null) => boolean;
};

export function createLocalStore<T>(key: string, parse: (raw: string | null) => T, empty: T): LocalStore<T> {
  const listeners = new Set<() => void>();
  let cacheFresh = false;
  let cachedRaw: string | null = null;
  let cachedValue: T = empty;

  const readRaw = (): string | null => {
    try {
      return window.localStorage.getItem(key);
    } catch {
      return null;
    }
  };

  const getSnapshot = (): T => {
    if (cacheFresh) return cachedValue;
    const raw = readRaw();
    if (raw !== cachedRaw) {
      cachedRaw = raw;
      cachedValue = raw === null ? empty : parse(raw);
    }
    cacheFresh = true;
    return cachedValue;
  };

  const emit = (): void => {
    cacheFresh = false;
    for (const l of listeners) l();
  };

  const onStorage = (e: StorageEvent): void => {
    if (e.key === null || e.key === key) emit();
  };

  const subscribe = (listener: () => void): (() => void) => {
    listeners.add(listener);
    if (listeners.size === 1) {
      cacheFresh = false;
      window.addEventListener("storage", onStorage);
    }
    return () => {
      listeners.delete(listener);
      if (listeners.size === 0) window.removeEventListener("storage", onStorage);
    };
  };

  const write = (update: (raw: string | null) => string | null): boolean => {
    try {
      const next = update(readRaw());
      if (next === null) window.localStorage.removeItem(key);
      else window.localStorage.setItem(key, next);
    } catch {
      return false;
    }
    emit();
    return true;
  };

  return {
    useValue: () => useSyncExternalStore(subscribe, getSnapshot, () => empty),
    getSnapshot,
    write,
  };
}
