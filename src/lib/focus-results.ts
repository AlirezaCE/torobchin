// After «تعویض» → «انتخاب» the /build page navigates to a NEW response and the
// results remount, so focus would drop to <body>. The swap panel leaves a
// short-lived mark; the new results read it on mount and focus their heading.
const KEY = "torobchin-focus-results";
const MAX_AGE_MS = 15_000;

export function markFocusResults(): void {
  try {
    sessionStorage.setItem(KEY, String(Date.now()));
  } catch {
    // storage blocked: focus simply stays where the browser puts it
  }
}

/** True once (and only for a fresh mark). */
export function consumeFocusResults(): boolean {
  try {
    const raw = sessionStorage.getItem(KEY);
    if (raw === null) return false;
    sessionStorage.removeItem(KEY);
    return Date.now() - Number(raw) < MAX_AGE_MS;
  } catch {
    return false;
  }
}
