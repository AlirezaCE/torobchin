import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

// Convention: UI strings live in src/lib/fa/<domain>.ts (one exported faXxx
// const per section). A client bundle carries every module it imports, so the
// server-only copy must never be imported by a "use client" file.
const SERVER_ONLY = ["about", "meta", "part"];
const SRC = join(__dirname, "..", "src");

function walk(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const p = join(dir, name);
    return statSync(p).isDirectory() ? walk(p) : /\.tsx?$/.test(name) ? [p] : [];
  });
}

describe("fa string modules", () => {
  const files = walk(SRC);

  it("no client component imports a server-only string module", () => {
    const offenders = files.filter((f) => {
      const text = readFileSync(f, "utf8");
      if (!/^\s*["']use client["']/.test(text)) return false;
      return SERVER_ONLY.some((m) => text.includes(`@/lib/fa/${m}"`));
    });
    expect(offenders).toEqual([]);
  });

  it("nothing imports the removed single-object @/lib/fa", () => {
    const offenders = files.filter((f) => /from "(@\/lib\/fa|\.\/fa)"/.test(readFileSync(f, "utf8")));
    expect(offenders).toEqual([]);
  });
});
