import { describe, expect, it } from "vitest";
import { MAX_RECENT_PARTS, parseRecent, recentExcluding, recordIntoRaw, type RecentPart } from "@/lib/recent-parts";

const part = (id: string, extra: Partial<RecentPart> = {}): RecentPart => ({
  id,
  name: `name ${id}`,
  category: "gpu",
  imageUrl: "https://img.test/a.jpg",
  priceToman: 1000,
  ...extra,
});

describe("recent parts", () => {
  it("records newest first and de-duplicates (moves to the top)", () => {
    let raw: string | null = null;
    for (const id of ["a", "b", "c"]) raw = recordIntoRaw(raw, part(id));
    raw = recordIntoRaw(raw, part("a", { priceToman: 5 }));
    const list = parseRecent(raw);
    expect(list.map((p) => p.id)).toEqual(["a", "c", "b"]);
    expect(list[0].priceToman).toBe(5);
  });

  it("keeps at most 8", () => {
    let raw: string | null = null;
    for (let i = 0; i < 12; i++) raw = recordIntoRaw(raw, part(`p${i}`));
    const list = parseRecent(raw);
    expect(list).toHaveLength(MAX_RECENT_PARTS);
    expect(list[0].id).toBe("p11");
    expect(list[7].id).toBe("p4");
  });

  it("skips corrupt entries, bad json, non-http images", () => {
    expect(parseRecent("{nope")).toEqual([]);
    expect(parseRecent('{"a":1}')).toEqual([]);
    const raw = JSON.stringify([part("a", { imageUrl: "javascript:alert(1)" }), { id: 5 }, "x", part("b")]);
    const list = parseRecent(raw);
    expect(list.map((p) => p.id)).toEqual(["a", "b"]);
    expect(list[0].imageUrl).toBeNull();
  });

  it("excludes the part being viewed", () => {
    const list = [part("a"), part("b")];
    expect(recentExcluding(list, "a").map((p) => p.id)).toEqual(["b"]);
    expect(recentExcluding(list, null)).toBe(list);
  });
});
