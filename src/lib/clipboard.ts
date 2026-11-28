/** Copy text: Clipboard API first; if it is missing or refused (http, old
 *  browsers, permissions) a hidden textarea + execCommand. Resolves false when
 *  nothing worked (the caller then tells the user to copy by hand). */
function legacyCopy(text: string): boolean {
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    return ok;
  } catch {
    return false;
  }
}

export async function copyText(text: string): Promise<boolean> {
  const clip = typeof navigator !== "undefined" ? navigator.clipboard : undefined;
  if (!clip?.writeText) return legacyCopy(text);
  try {
    await clip.writeText(text);
    return true;
  } catch {
    return legacyCopy(text);
  }
}
