// Browser-side calls to the Django backend through the same-origin `/api`
// rewrite (next.config.ts). Kept apart from api.ts, which is server-only: it
// reads next/headers to forward the visitor's IP and talks to API_ORIGIN.
import type {
  AlternativesResponse,
  BuildPartsMap,
  BuildRequest,
  CustomBuildResponse,
  SwapCategory,
} from "@/lib/view-types";

/** A non-2xx answer (400 = a part is unknown / no longer priced / incompatible, 429 = rate limited). */
export class ClientApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function postJson<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) throw new ClientApiError(res.status, `POST ${path} -> ${res.status}`);
  return (await res.json()) as T;
}

/** POST /api/build/alternatives — parts of `category` that fit the rest of `parts`. */
export function fetchAlternatives(
  request: BuildRequest,
  parts: BuildPartsMap,
  category: SwapCategory,
  signal?: AbortSignal,
): Promise<AlternativesResponse> {
  return postJson<AlternativesResponse>("/api/build/alternatives", { request, parts, category }, signal);
}

/** POST /api/build/custom — the «سیستم شخصی‌سازی‌شده» card for a complete part set. */
export function fetchCustomBuild(
  request: BuildRequest,
  parts: BuildPartsMap,
  signal?: AbortSignal,
): Promise<CustomBuildResponse> {
  return postJson<CustomBuildResponse>("/api/build/custom", { request, parts }, signal);
}
