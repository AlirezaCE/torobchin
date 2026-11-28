import { cookies } from "next/headers";
import { notFound } from "next/navigation";
import Container from "@/components/layout/Container";
import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";
import AdminLogin from "./AdminLogin";
import MatchForm from "./MatchForm";
import PriceRunsSection from "./PriceRunsSection";
import { ApiError, fetchJson } from "@/lib/api";
import { ADMIN_COOKIE, adminToken, verifyAdminSession } from "@/lib/admin-auth";
import { faAdmin } from "@/lib/fa/admin";
import { formatToman, toFaDigits } from "@/lib/format";
import { RUNS_PAGE_SIZE, parseRunsOffset, type PriceHealth, type PriceRunsPage } from "@/lib/price-runs";

export const dynamic = "force-dynamic";

type SP = Record<string, string | string[] | undefined>;

type Candidate = { id: string; name: string; score: number };
type Row = {
  id: string;
  title: string;
  shopName: string;
  priceToman: number;
  current: string | null;
  matchMethod: string;
  candidates: Candidate[];
};
type UnknownGameRow = { title: string; count: number; lastSeen: string };

export default async function AdminPage({ searchParams }: { searchParams: Promise<SP> }) {
  const sp = await searchParams;
  const store = await cookies();
  const session = store.get(ADMIN_COOKIE)?.value;
  const token = adminToken();
  // the cookie holds a signed, expiring session (C3), never the token itself
  if (!token || !verifyAdminSession(session)) {
    return <AdminLogin error={sp.error === "1"} />;
  }

  let rows: Row[];
  let unknownGames: UnknownGameRow[] = [];
  let health: PriceHealth | null = null;
  let runs: PriceRunsPage | null = null;
  const runsOffset = parseRunsOffset(sp.runs);
  try {
    // server-to-server call: the token goes in a header, never in the URL
    const [unmatched, unknown, healthData, runsData] = await Promise.all([
      fetchJson<{ rows: Row[] }>("/api/admin/unmatched", {
        headers: { "x-admin-token": token },
      }),
      fetchJson<{ rows: UnknownGameRow[] }>("/api/admin/unknown-games", {
        headers: { "x-admin-token": token },
      }).catch(() => ({ rows: [] as UnknownGameRow[] })),
      // the price section is secondary: a failure there must not hide the page
      fetchJson<PriceHealth>("/api/health").catch(() => null),
      fetchJson<PriceRunsPage>(`/api/admin/price-runs?offset=${runsOffset}&limit=${RUNS_PAGE_SIZE}`, {
        headers: { "x-admin-token": token },
      }).catch(() => null),
    ]);
    health = healthData;
    runs = runsData;
    rows = unmatched.rows;
    unknownGames = unknown.rows;
  } catch (err) {
    // Django answers 404 when it rejects the token (e.g. ADMIN_TOKEN in
    // backend/.env differs from the frontend one) — keep the page hidden then.
    if (err instanceof ApiError && err.status === 404) notFound();
    return (
      <Container>
        <Card large className="my-6">
          <h1 className="text-xl font-bold text-ink mb-2">{faAdmin.title}</h1>
          <p role="alert" className="text-sm text-danger-ink">{faAdmin.backendError}</p>
        </Card>
      </Container>
    );
  }

  return (
    <Container>
      <div className="flex items-center justify-between gap-3 my-4">
        <h1 className="text-xl font-bold text-ink">{faAdmin.title}</h1>
        <form method="post" action="/admin/session">
          <input type="hidden" name="logout" value="1" />
          <Button variant="neutral" type="submit">{faAdmin.logout}</Button>
        </form>
      </div>
      {rows.length === 0 ? (
        <div className="bg-surface rounded-lg p-6 text-sm text-muted">{faAdmin.empty}</div>
      ) : (
        <div className="flex flex-col gap-3">
          {rows.map((row) => (
            <div key={row.id} className="bg-surface rounded-lg p-4">
              <p className="text-sm font-bold text-ink" dir="auto">{row.title}</p>
              <p className="text-[13px] text-muted mt-1">
                {row.shopName} • {formatToman(row.priceToman)} • {faAdmin.current}: {row.current ?? "—"} ({row.matchMethod})
              </p>
              <MatchForm offerId={row.id} candidates={row.candidates} />
            </div>
          ))}
        </div>
      )}

      <PriceRunsSection health={health} runs={runs} />

      <div className="mt-8">
        <h2 className="text-lg font-bold text-ink mb-1">{faAdmin.unknownGamesTitle}</h2>
        <p className="text-[13px] text-muted mb-3">{faAdmin.unknownGamesHint}</p>
        {unknownGames.length === 0 ? (
          <div className="bg-surface rounded-lg p-6 text-sm text-muted">{faAdmin.unknownGamesEmpty}</div>
        ) : (
          <div className="bg-surface rounded-lg p-4 flex flex-col gap-2">
            {unknownGames.map((row) => (
              <div key={row.title} className="flex items-center justify-between text-sm">
                <span className="text-ink" dir="auto">{row.title}</span>
                <span className="text-muted">{faAdmin.unknownCount(toFaDigits(row.count))}</span>
              </div>
            ))}
          </div>
        )}
      </div>
      <div className="h-8" />
    </Container>
  );
}
