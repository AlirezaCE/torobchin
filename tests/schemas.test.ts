import { describe, expect, it } from "vitest";
import { BuildQuerySchema } from "@/lib/schemas";

describe("BuildQuerySchema (/build?… query)", () => {
  it("keeps the legacy default: a bare budget link is a Warzone build", () => {
    expect(BuildQuerySchema.parse({ budget: "80" }).games).toEqual(["warzone"]);
  });

  it("does not add Warzone to a link that names apps but no games", () => {
    const q = BuildQuerySchema.parse({ budget: "350", apps: "render-cpu" });
    expect(q.games).toEqual([]);
    expect(q.apps).toEqual(["render-cpu"]);
  });

  it("keeps an explicitly empty games list empty", () => {
    expect(BuildQuerySchema.parse({ budget: "80", games: "", apps: "design" }).games).toEqual([]);
    expect(BuildQuerySchema.parse({ budget: "80", games: "" }).games).toEqual([]);
  });

  it("keeps explicit games next to apps and the other fields", () => {
    const q = BuildQuerySchema.parse({ budget: "150", games: "warzone,cs2", apps: "design", res: "1440p", target: "144", ram: "32" });
    expect(q.games).toEqual(["warzone", "cs2"]);
    expect(q.apps).toEqual(["design"]);
    expect(q.res).toBe("1440p");
    expect(q.target).toBe(144);
    expect(q.ram).toBe(32);
  });

  it("still rejects invalid input", () => {
    expect(BuildQuerySchema.safeParse({ budget: "abc" }).success).toBe(false);
    expect(BuildQuerySchema.safeParse({}).success).toBe(false); // budget missing
    expect(BuildQuerySchema.safeParse({ budget: "200", games: "not a game!" }).success).toBe(false);
    expect(BuildQuerySchema.safeParse({ budget: "200", apps: "render-cpu", res: "4k" }).success).toBe(false);
  });

  it("brings any budget into the 150–1000 scale instead of failing", () => {
    // old links were made when a build cost 60-120M; garbage is still rejected
    expect(BuildQuerySchema.parse({ budget: "10" }).budget).toBe(150);
    expect(BuildQuerySchema.parse({ budget: "80" }).budget).toBe(150);
    expect(BuildQuerySchema.parse({ budget: "5000" }).budget).toBe(1000);
    expect(BuildQuerySchema.parse({ budget: "203.6" }).budget).toBe(204);
  });
});
