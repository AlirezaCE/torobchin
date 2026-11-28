import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SAVED_BUILDS_KEY, removeFromRaw, saveIntoRaw, parseSaved, type SavedBuild } from "@/lib/saved-builds";

const build = (id: string, extra: Partial<SavedBuild> = {}): SavedBuild => ({
  id,
  savedAt: "2026-11-28T10:00:00.000Z",
  url: "/build?budget=300",
  badge: "value",
  title: "t",
  summary: "s",
  totalToman: 1,
  specs: [],
  perGame: [],
  perApp: [],
  parts: [],
  ...extra,
});

// an entry today's validator rejects (e.g. written by another version)
const FOREIGN = { id: "future", savedAt: "2026-01-01T00:00:00Z", url: "/build?x=1", v: 2, shape: "new" };

describe("saveIntoRaw / removeFromRaw keep unknown entries", () => {
  const raw = JSON.stringify([build("a"), FOREIGN, "junk", build("b")]);

  it("save puts the build first and leaves invalid raw entries untouched", () => {
    const out = JSON.parse(saveIntoRaw(raw, build("c")));
    expect(out.map((x: { id?: string }) => (typeof x === "string" ? x : x.id))).toEqual(["c", "a", "future", "junk", "b"]);
    expect(out[2]).toEqual(FOREIGN);
  });

  it("re-saving the same id replaces it and moves it to the top", () => {
    const out = JSON.parse(saveIntoRaw(raw, build("b", { title: "new" })));
    expect(out[0].title).toBe("new");
    expect(out.filter((x: { id?: string }) => x.id === "b")).toHaveLength(1);
    expect(out).toContainEqual(FOREIGN);
  });

  it("only valid entries count towards the cap", () => {
    const out = JSON.parse(saveIntoRaw(raw, build("c"), 2));
    expect(parseSaved(JSON.stringify(out)).map((b) => b.id)).toEqual(["c", "a"]);
    expect(out).toContainEqual(FOREIGN);
    expect(out).toContain("junk");
  });

  it("delete removes only the matching id", () => {
    const out = JSON.parse(removeFromRaw(raw, "a"));
    expect(out).toHaveLength(3);
    expect(out).toContainEqual(FOREIGN);
    // an invalid entry can be deleted by its id too
    expect(JSON.parse(removeFromRaw(raw, "future"))).toHaveLength(3);
  });

  it("empty / unreadable storage starts a fresh list", () => {
    expect(JSON.parse(saveIntoRaw(null, build("a")))).toHaveLength(1);
    expect(JSON.parse(saveIntoRaw("{not json", build("a")))).toHaveLength(1);
    expect(JSON.parse(saveIntoRaw('{"an":"object"}', build("a")))).toHaveLength(1);
    expect(removeFromRaw(null, "a")).toBe("[]");
  });
});

describe("saved-builds store snapshot cache", () => {
  let data: Record<string, string>;
  let getItem: ReturnType<typeof vi.fn>;
  let storageListener: ((e: { key: string | null }) => void) | null;

  beforeEach(() => {
    vi.resetModules();
    data = {};
    storageListener = null;
    getItem = vi.fn((k: string) => data[k] ?? null);
    vi.stubGlobal("window", {
      localStorage: {
        getItem,
        setItem: (k: string, v: string) => void (data[k] = v),
        removeItem: (k: string) => void delete data[k],
      },
      addEventListener: (_: string, l: (e: { key: string | null }) => void) => void (storageListener = l),
      removeEventListener: () => void (storageListener = null),
    });
  });
  afterEach(() => vi.unstubAllGlobals());

  const load = () => import("@/lib/use-saved-builds");

  it("reads localStorage once for repeated snapshots, with a stable identity", async () => {
    data[SAVED_BUILDS_KEY] = JSON.stringify([build("a")]);
    const store = await load();
    const first = store.getSavedBuildsSnapshot();
    for (let i = 0; i < 50; i++) expect(store.getSavedBuildsSnapshot()).toBe(first);
    expect(getItem).toHaveBeenCalledTimes(1);
  });

  it("our own writes invalidate the cache and notify", async () => {
    const store = await load();
    expect(store.getSavedBuildsSnapshot()).toEqual([]);
    expect(store.saveBuild(build("a"))).toBe(true);
    expect(store.getSavedBuildsSnapshot().map((b) => b.id)).toEqual(["a"]);
    expect(store.deleteSavedBuild("a")).toBe(true);
    expect(store.getSavedBuildsSnapshot()).toEqual([]);
  });

  it("a storage event (other tab) invalidates the cache and notifies subscribers", async () => {
    // capture the store contract the hook hands to React
    let subscribe!: (l: () => void) => () => void;
    vi.doMock("react", () => ({
      useSyncExternalStore: (sub: (l: () => void) => () => void) => {
        subscribe = sub;
        return [];
      },
    }));
    const store = await load();
    store.useSavedBuilds();
    const listener = vi.fn();
    const unsubscribe = subscribe(listener);
    expect(store.getSavedBuildsSnapshot()).toEqual([]);

    data[SAVED_BUILDS_KEY] = JSON.stringify([build("x")]);
    // no event yet: cached, no storage read per call
    expect(store.getSavedBuildsSnapshot()).toEqual([]);
    storageListener?.({ key: "unrelated" });
    expect(listener).not.toHaveBeenCalled();
    storageListener?.({ key: SAVED_BUILDS_KEY });
    expect(listener).toHaveBeenCalledTimes(1);
    expect(store.getSavedBuildsSnapshot().map((b) => b.id)).toEqual(["x"]);
    unsubscribe();
    vi.doUnmock("react");
  });

  it("saveBuild keeps foreign raw entries in storage", async () => {
    data[SAVED_BUILDS_KEY] = JSON.stringify([FOREIGN, build("a")]);
    const store = await load();
    store.saveBuild(build("b"));
    const stored = JSON.parse(data[SAVED_BUILDS_KEY]);
    expect(stored).toContainEqual(FOREIGN);
    expect(store.getSavedBuildsSnapshot().map((b) => b.id)).toEqual(["b", "a"]);
  });
});
