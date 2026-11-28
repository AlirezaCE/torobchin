"use client";

import { createLocalStore } from "@/lib/local-store";
import { LAST_SEARCH_KEY, parseLastSearch, serializeLastSearch } from "@/lib/last-search";
import type { FormValues } from "@/lib/build-query";

const store = createLocalStore<FormValues | null>(LAST_SEARCH_KEY, parseLastSearch, null);

/** The last successful home-form search, or null (also on the server and
 *  during hydration, so the first render matches the server HTML). */
export const useLastSearch = store.useValue;

export function rememberLastSearch(values: FormValues): boolean {
  return store.write(() => serializeLastSearch(values));
}

export function forgetLastSearch(): boolean {
  return store.write(() => null);
}
