// A /build link (or one `b=` value of /compare) -> the request + parts the
// custom-build endpoint takes. Shared by the /build page, /compare and the
// saved-builds re-pricing, so all read a link exactly the same way.
import { BuildQuerySchema, type BuildQuery } from "@/lib/schemas";
import { searchParamsOfQuery } from "@/lib/build-query";
import type { BuildRequest } from "@/lib/view-types";

/** The BuildRequest a parsed query stands for (legacy ram32=1 links mean ram=32). */
export function requestFromQuery(q: BuildQuery): BuildRequest {
  const ramGb = (q.ram32 === "1" && q.ram < 32 ? 32 : q.ram) as 16 | 32 | 64;
  const daily = q.usage === "daily";
  return {
    budgetToman: q.budget * 1_000_000,
    ...(q.usage ? { usage: q.usage } : {}),
    games: daily ? [] : q.games,
    apps: daily ? [] : q.apps,
    resolution: q.res,
    ram32: q.ram32 === "1" || ramGb >= 32,
    ramGb,
    targetFps: q.target > 0 ? q.target : null,
  };
}

/** Parse "budget=…&games=…&parts=…" (or a "/build?…" URL). null = malformed.
 *  `parts`: undefined = absent, null = malformed, else the map. */
export function parseBuildLink(query: string): BuildQuery | null {
  const parsed = BuildQuerySchema.safeParse(searchParamsOfQuery(query));
  return parsed.success ? parsed.data : null;
}
