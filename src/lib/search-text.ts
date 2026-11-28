// Text matching for the game filter (and any other Persian search box): what a
// user types and what the data contains often differ only in invisible or
// look-alike characters. Both sides go through normalizeSearchText().
import { normalizeDigits } from "@/lib/format";

/** Lower-case, Arabic ي/ك/ە → Persian ی/ک/ه, Persian/Arabic digits → ASCII,
 *  and without ZWNJ/ZWJ, tatweel and diacritics (so «می‌خواهم» = «میخواهم»). */
export function normalizeSearchText(s: string): string {
  return normalizeDigits(s)
    .replace(/[يىی]/g, "ی") // ي ى → ی
    .replace(/[كک]/g, "ک") // ك → ک
    .replace(/ە/g, "ه") // ە → ه
    .replace(/[‌‍‎‏ـً-ٰٟ]/g, "")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim();
}

/** Does `haystack` contain the typed `query` (after normalising both)?
 *  An empty query matches everything. */
export function matchesSearch(haystack: string, query: string): boolean {
  const q = normalizeSearchText(query);
  return q === "" || normalizeSearchText(haystack).includes(q);
}
