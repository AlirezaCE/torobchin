// A refused part set: POST /api/build/custom and /api/build/alternatives answer
//   400 {"error":"invalid","reason":"unknown|unpriced|unusable|missing|below-limits|incompatible",
//        "part":"gpu|cpu|motherboard|ram|ssd|psu|case|cooler"}
// Pure helpers shared by the browser client (api-client.ts), the server fetch
// helper (api.ts consumers) and the UI texts.
import { faCategories } from "@/lib/fa/common";
import { faSwap } from "@/lib/fa/swap";
import { CATEGORY_VALUES, type Category, type InvalidReason } from "@/lib/view-types";

export const INVALID_REASONS: InvalidReason[] = ["unknown", "unpriced", "unusable", "missing", "below-limits", "incompatible"];

/** reason / part of a 400 body; anything unexpected (older backend) -> nulls. */
export function invalidDetail(body: unknown): { reason: InvalidReason | null; part: Category | null } {
  const o = typeof body === "object" && body !== null ? (body as Record<string, unknown>) : {};
  const reason = INVALID_REASONS.find((r) => r === o.reason) ?? null;
  const part = CATEGORY_VALUES.find((c) => c === o.part) ?? null;
  return { reason, part };
}

/** The sentence that says WHAT is wrong, e.g. «قطعهٔ کارت گرافیک دیگر قیمت ندارد».
 *  null when the backend sent no usable reason (the caller shows its generic text). */
export function invalidMessage(reason: InvalidReason | null, part: Category | null): string | null {
  if (!reason) return null;
  const r = faSwap.reasons;
  const cat = part ? (faCategories[part] ?? part) : null;
  switch (reason) {
    case "unknown":
      return cat ? r.unknownPart(cat) : r.unknown;
    case "unpriced":
      return cat ? r.unpricedPart(cat) : r.unpriced;
    case "unusable":
      return cat ? r.unusablePart(cat) : r.unusable;
    case "missing":
      return cat ? r.missingPart(cat) : r.missing;
    case "below-limits":
      return cat ? r.belowLimitsPart(cat) : r.belowLimits;
    case "incompatible":
      if (part === "cpu" || part === "ram") return r.incompatibleBoard(cat ?? "");
      return cat ? r.incompatiblePart(cat) : r.incompatible;
  }
}
