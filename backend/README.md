# Torobchin Backend (Django)

The API + data engine for ترب‌چین, ported from the original Next.js API routes
(Prisma/SQLite/TypeScript) to **Django 6 + PostgreSQL + Pydantic**. The Next.js
frontend in the parent folder proxies `/api/*` here (`API_ORIGIN`).

## Stack

- Python 3.14 (`py -3.14`), Django 6, psycopg 3, Pydantic v2 (strict request validation, exact
  `400 {"error":"invalid"}` / `404 {"error":"not_found"}` / `500 {"error":"server"}` contract)
- httpx (LLM client + crawler), BeautifulSoup + lxml (parsing), stdlib `robotparser`
- No DRF, no sessions/auth — plain views returning JSON

## Layout

```
config/          Django project (settings, urls, wsgi)
core/
  models.py      Shop, GpuChip, CpuModel, Product, Offer, PriceSnapshot
  views.py       8 original endpoints + /api/filters, /api/about, /api/admin/unmatched, /api/health
  schemas.py     Pydantic request models (mirror of the old zod schemas)
  domain/        recommendation engine: fps, psu, compat, generator, frontier,
                 recommend, upgrade, explain_template, catalog (TTL until the next offer expiry + shared version),
                 selection (price-sorted part picking), workloads (game/tier/app registry),
                 workload_score (software profiles)
  intent/        Persian rules parser
  llm/           httpx client, intent, explain (+ number guard), extract
  matching/      detect, extract, aliases, match (rule/LLM/manual)
  crawler/       fetcher, robots, discover, jsonld, parse_price (legacy shop crawler, optional)
  requirements/  Steam "recommended specs" fetch + parser (unknown games -> demand tier)
  management/commands/  seed, seed_sample_offers, crawl, match, eval_matching, eval_fps,
                 eval_workloads, fetch_game_reqs, torob_prices, prune_snapshots, price_age,
                 price_scheduler
  datafiles.py   reads data/*.json; registry files are parsed once per file change (mtime)
  ratelimit.py   per-IP limits on the shared counter table + trusted-proxy client IP
  counters.py    shared counters (rate limits, Steam cap, catalog version): one SQL statement each
  cache_backend.py  DatabaseCache with an atomic incr() (the shared cache)
  middleware.py  request id + one access line per request (method, path, status, ms, client IP)
  logfmt.py      request-id log filter, JSON log formatter (LOG_FORMAT=json)
  httpcache.py   ETag / Cache-Control / 304 for the public GETs
  price_schedule.py  pure schedule rules of the `prices` service
data/            games, game-tiers, apps, gpu-chips, cpus, gpu-perf-legacy, parts-generic,
                 brand-aliases, shops, labeled-titles, fps-validation, workload-validation,
                 eval-results (JSON)
tests/           pytest port of the old vitest suite + API smoke + crawler parser tests
```

## Dev workflow

```bash
py -3.14 -m venv .venv
.venv/Scripts/pip install -r requirements-dev.txt    # Windows; Linux: .venv/bin/pip (prod image: requirements.txt only)
cp .env.example .env
# Postgres on host port 5433 (5432 is usually taken):
docker run -d --name frameyab-pg -e POSTGRES_USER=frameyab -e POSTGRES_PASSWORD=frameyab -e POSTGRES_DB=frameyab -p 5433:5432 postgres:17-alpine

.venv/Scripts/python manage.py migrate
.venv/Scripts/python manage.py seed
.venv/Scripts/python manage.py seed_sample_offers
.venv/Scripts/python manage.py runserver 127.0.0.1:8000
```

Tests: `.venv/Scripts/python -m pytest tests` (from this folder; Postgres must be running —
DB tests use the `test_frameyab` database).

Seed parity: `seed_sample_offers` uses the same mulberry32 + FNV-1a PRNG stream as the
original TS script, so sample prices are bit-identical (see `tests/test_prng.py` golden values).

## Commands (besides standard Django ones)

| Command | Purpose |
|---|---|
| `seed` | Upsert chips/CPUs/generic products/real shops from `data/*.json` (idempotent) |
| `seed_sample_offers [--only-generic]` | Deterministic sample offers / estimated prices |
| `crawl [--shop id] [--limit n]` | Polite crawler (robots.txt, crawl-delay, 3 retries) |
| `match [--all]` | Match offers to products (rules → LLM → manual review) |
| `eval_matching [--llm]` | Category + exact-model accuracy on `data/labeled-titles.json` (214 rows, 202 real Torob titles; `"chipId": null` = a model outside the catalog that must not resolve) |
| `eval_fps` | FPS model MAPE on `data/fps-validation.json` |
| `eval_workloads` | Reference-anchor check + software-score MAPE on `data/workload-validation.json` |
| `fetch_game_reqs` | Fetch Steam recommended specs for `games.json` titles (offline tier data) |
| `torob_prices` | Real Torob prices for the whole catalog (run from inside Iran; ~72h validity) |
| `prune_snapshots [--dry-run]` | Price history: older than 30 days -> one row per product per local (Asia/Tehran) day (the day's minimum); older than 365 days -> deleted |
| `price_scheduler [--check]` | Daily price refresh loop of the compose `prices` service (see "Price service") |
| `price_age [--max-hours 48] [--min-coverage F]` | Age of the newest real price + coverage (priced/total, oldest valid price); prints `STALE PRICES: ...` / `LOW PRICE COVERAGE: ...` and exits 1 when stale or coverage < `PRICE_COVERAGE_MIN` (0.75) |

Prices come from `torob_prices` (the compose service `prices` runs it daily, then
prune_snapshots after a successful run, then price_age, which writes a `STALE PRICES` line to the
log when the newest price is over 48 h old; see "Price service" below). The shop crawler (`crawl` + `match`) is **legacy/optional**: no shop is enabled in
`data/shops.json` and nothing runs it on a schedule; it is kept because the admin "unmatched
offers" review (`/admin`, `/api/admin/unmatched`, `/api/admin/match`) works on its offers.

## Workload (software) data

A build request can carry software profiles (`apps.json`) next to games. Each profile is scored
with an Amdahl-style harmonic form over three indices, reference system i5-12400F + RTX 4060 = 100:

| Index | Lives in | Meaning | Source (2026-11-23) |
|---|---|---|---|
| `singleIndex` / `multiIndex` | `cpus.json` | Cinebench 2024 single / multi | cpu-monkey.com (4 CPUs converted from R23 with same-source factors) |
| `computeIndex` | `gpu-chips.json` | Cycles GPU render speed (OptiX / HIP) | Blender Open Data medians, normalised per Blender version; RX 580 = estimate (no HIP data) |
| `perfIndex` | `gpu-chips.json` | Raster / gaming speed | original spec values (still PLACEHOLDER — see the root README) |

Profile weights (`weights.cpuSingle / cpuMulti / gpuCompute`, sum = 1):

- `design`, `video-edit`, `motion`: fitted on individual public results of Puget Bench
  (Photoshop 27.6–28, Premiere Pro 2.0, DaVinci Resolve 2.0, After Effects 25.3–26), R² 0.75–0.93.
  `video-edit` blends Premiere Pro (55%) and Resolve (45%).
- `render-gpu`, `render-cpu`: from Blender Open Data (CPU-side scene sync is 3.8% of a GPU render
  on the reference card and 2.4% of a CPU render on the reference CPU; CPU rendering tracks the
  Cinebench multi index 1:1).
- `cad`: CPU split from Puget's engineering CPU data; GPU share analytical. `realtime-arch`:
  analytical. Both stay `verified: false`.

Each profile carries an `evidence` note with its exact source. Optional profile fields:

- `gpuIndex: "perf"` — score the GPU term against `perfIndex` instead of `computeIndex`. Viewport
  work (real-time archviz, CAD) is raster bound and the two indices differ 2×+ on AMD cards.
- `gpuIndexFloor` — floor for the GPU index inside the formula. The Puget-fitted weights were
  validated on cards down to an index of ~40; below that real apps saturate while `1/index` keeps
  growing. Render profiles set no floor (the scaling there is measured down to 6.5).
- `cpuFeature: {kind: quicksync}` — an informational check only. Puget's current Premiere Pro and
  Resolve results show no measurable QuickSync gain (fitted factor 0.96–1.00), so no `bonus` is set.
- `gpuVendor` — `prefer` multiplies other vendors by `factor` (render-gpu: 0.9, a judgement call:
  the Cycles gap is already inside `computeIndex`; Octane is NVIDIA-only, V-Ray GPU runs
  relatively better on AMD, Redshift worse).

`manage.py eval_workloads` verifies the reference anchor and prints the MAPE over
`data/workload-validation.json` (53 rows: Blender Open Data + Puget Bench; the 7 reference-system
rows are 100 by construction and are not counted, so the MAPE covers 46 systems). The weights were
fitted on the same public sources, so the number is a goodness of fit, not a held-out test. Known gap:
high-core Zen 4/5 parts render 15–23% faster in Cycles than their Cinebench multi index suggests.

Level bands («پایه / مناسب / حرفه‌ای»): the root `levels` of `apps.json` (80 / 160) are the default. A
profile may carry its own `levels`; `design`, `video-edit` and `motion` do, calibrated on the
public Puget results (basic below the 10th percentile, pro from the 75th): with the global bands
«حرفه‌ای» was reached by 1% of real Photoshop systems and by ~40% of video-editing ones.

## Game FPS references

`fps = min(gpuRefFps × perfIndex/100, cpuRefFps × gamingIndex/100)`, reference RTX 4060 / i5-12400F.

- Benchmarked games (`gpuRefFps` + `cpuRefFps` in `games.json`): `warzone` and `cyberpunk`
  (`1080p`) now carry measured values, see the record's `source`. `cs2`, `eafc`, `gta5`, the
  `1440p` value of `cyberpunk` and every `cpuRefFps` of a benchmarked game are still PLACEHOLDER.
- Tiered games take their numbers from `game-tiers.json`, but a record may carry a measured
  `gpuRefFps` / `cpuRefFps` for the resolutions that were measured (`blackmyth`, `hogwarts`,
  `rdr2`, `valorant`); the rest still comes from the tier. The four tier records and `maxRecPerf`
  are PLACEHOLDER.
- All measured numbers are average FPS from ComputerBase editorial test systems (fixed CPU for GPU
  tests, fixed GPU for CPU tests), highest preset, no ray tracing, native unless the `source`
  says "DLSS/FSR Quality". CS2 keeps its competitive-settings numbers: the very-high preset
  measurement for the RTX 4060 is 105.6 (1080p) / 67.5 (1440p) and 165 at 1280×960 low.
- `manage.py eval_fps` compares the model with `data/fps-validation.json`: 21 held-out ComputerBase
  rows for 10 cards other than the reference (Cyberpunk 1080p, Black Ops 6 1080p/1440p). The 3 RTX 4060
  rows carry `"calibration": true` — the reference numbers come from them — and are shown but not
  counted. MAPE 7.3%; the worst rows are the RTX 2060 in Cyberpunk (22%) and the RX 7600 in Black Ops 6
  (18%): one perfIndex per card cannot express per-game vendor differences.
- `perfIndex` was cross-checked against 3DMark Time Spy graphics scores (via howmanyfps.com) and
  against the per-game ComputerBase charts: within ±10% of the charts for mainstream cards.
  `gamingIndex` was checked against CPU-limited charts (Valorant, Red Dead Redemption 2 with an
  i5-12400): i3-12100F 87% / 85% of the 12400 (index 85), i5-10400F 84% / 93% (index 82).

## Torob price basis (`manage.py torob_prices`)

For every catalog product the command stores ONE Torob listing as the price basis:

1. Listings must match exactly (same extractors as the shop crawler) and sit inside the MSRP band:
   `msrp × 100k` to `msrp × 2.5M` toman (used/open-box/laptop/bundle listings are dropped).
2. **Corroborated minimum**: the cheapest listing that has another distinct listing within +50%
   above it. Torob shows the lowest advertised price, and a few listings are stale or click-bait
   (a 1TB NVMe at 2.9M, 16GB DDR4 at 3M, an RTX 5070 Ti at 173M) — an isolated minimum never
   becomes the basis. If no two listings are that close, the upper median is used.
3. If fewer than 3 distinct listings pass the checks, the search is repeated (up to 2 extra
   requests) and the results merged, because Torob shuffles its result list between requests.
4. CPU coolers are classified from the title (stock/low-profile fans and «مایع» liquid coolers
   are never a tower tier; one query serves both tiers).
5. A RAM tier is priced as a pair of the half-capacity tier when that is cheaper (the offer's
   title says «2 عدد: …», its URL is the module page plus `#x2`).
6. Stored offers whose listing is still returned but no longer passes the checks are pruned.
   A product keeps ONE Torob offer that is updated in place when the chosen listing changes, and
   every price snapshot also stores its product, so neither a new listing nor a pruned offer loses
   the part page's price history. The whole write phase is one transaction; afterwards the shared
   catalog version is bumped so every API worker rebuilds its catalog within ~5 s.
   A snapshot is written whenever the price/listing changes and in any case once per product per
   local day (Asia/Tehran), so the part page's 30-day chart has a point every day.
7. Searches that fail (Torob's HTTP 490 / network) are repeated: `--retries N` after `--retry-wait-min M`
   minutes each (default 0 = off). When more than `--max-failed` (default 5) searches still failed,
   the command writes what it found and then exits with **code 4** (`TOO MANY FAILED SEARCHES` on
   stderr); the `prices` service logs it, still prunes, and still runs `price_age`.

Run it from inside Iran daily; a price stays usable for 14 days (`OFFER_MAX_AGE_HOURS`, 336 h) so Torob throttling for a few days does not empty the catalog. Torob limits bursts with
HTTP 490 and the quota depends on what the IP did in the last hour or so, not only on the delay: a daily run
started 30 min after a manual one lost 28 of its 65 searches at 8 s spacing, and on 2026-11-29 8 s spacing was
throttled after one search. A throttled search is not retried inline; three in a row end the pass until the
cool-down. Use `--delay-ms 180000 --retries 2 --retry-wait-min 60` (one search every 3 min, ~3 h for the catalog).

## Budget scale

`POST /api/build` accepts `budgetToman` from **150M to 1,000M toman** (`core/budget.py`); the form
defaults to **200M** (`src/lib/budget.ts`, which mirrors the same numbers — keep both in sync).
The upgrade page takes 5M to 1,000M for the parts to replace (default 100M).

Calibrated on real Torob prices (2026-11-24): the cheapest possible build is ~154M (an RTX 3050 at
70M is the least expensive new GPU with a price) and a top build (RTX 5080 581M + Ryzen 9 + 32 GB
DDR5 126M + …) is ~900M. The old 20–400M scale turned every budget under 154M into "no result"
(80M default included) and never fit the two fastest cards. Links made with the old scale are
clamped, not rejected (`/build?budget=80` → 150).

## Usage, results-page filters and daily-jobs mode (2026-11-25)

- `BuildRequest.usage`: `"gaming" | "work" | "daily" | null`. Only `"daily"`
  may have empty `games` and `apps`; `"daily"` together with games or apps is
  400. No `usage` = the old behaviour (>= 1 workload, games + apps may combine).
- **Daily mode** (`generator.generate_daily_builds`): no graphics card. Only CPUs
  with `igpu: true` (`cpus.json` → `CpuModel.igpu`, migration `0006_cpu_igpu`),
  cheapest compatible motherboard + RAM (>= the chosen RAM), cheapest SSD of
  >= 500 GB (the 512 GB tier), PSU sized for the CPU alone
  (`required_psu_w(cpu, 0)` → 450 W), stock cooler where the box has one.
  Score = `0.6 × singleIndex + 0.4 × multiIndex` (i5-12400F = 100), ranked per
  million toman; cards `value` / `best` («بیشترین عملکرد») / `stretch`, no
  target card, no limiter, no diminishing-returns sentence, no GPU compat
  lines. Templates `*_template_daily`, facts `build_facts_daily` (`mode: "daily"`).
- **Filters** (`core/domain/filters.py`): every `/api/build` response carries
  `filters: {ram, res, target}`. RAM = capacities >= the highest `rec.ramGb`
  (else `min.ramGb`) of the selection in `data/requirements.json` (steam-<id>
  games: stored recRamGb). `res` (gaming only) offers 1440p when a catalog GPU
  has the 1440p VRAM need of every selected game. `target` (gaming only) =
  `0` + the goals at least one catalog CPU+GPU pair reaches in EVERY selected
  game at the effective resolution. A request outside the filters is
  normalised (smallest allowed RAM, 1080p, no target) and `input` echoes the
  effective values.
- **`card.specs`** = `{ram: {type, capacityGb}, storage: {type, capacityGb}, cpu, gpu|null}`
  from product fields (`memoryType`, `capacityGb`, `interface`, `cpuModel.name`, `gpuChip.name`).
- **`data/requirements.json`**: official min/rec requirements per game, tier and
  work type (`source`, `fetchedAt`, `min`/`rec` = `{cpu, gpu, ramGb, storageGb}`).
  Games with a Steam page come from Steam appdetails `pc_requirements`; Warzone,
  Valorant, LoL, Fortnite and EA FC from the publisher; work types from the
  vendors' pages (a work type = the highest need of its programs); tiers = the
  highest need among their member games. Adobe / Autodesk / SolidWorks /
  blender.org are geo-blocked from Iran, so those were read from archived
  copies of the official pages (Common Crawl 2026 captures; Blender: Arquivo.pt
  2025-03-05, pre-Blender 5.0 — re-check) — see each entry's `readVia` /
  `snapshotDate` / `note`. Adobe "recommended" RAM = the 4K figure (32 GB);
  Revit "Value" tier = rec; Twinmotion "High-end" = rec.
  `tests/test_requirements_data.py` fails when an id has no entry.
- Parity: `parity_check.py compare <baseline> --strip-new` drops `filters` and
  `card.specs` before comparing.

## Security and operations (2026-11-28)

- **Secret key**: with `DJANGO_DEBUG` off, an empty or default `DJANGO_SECRET_KEY` (`change-me`,
  `dev-insecure-key`) stops the process at start (`ImproperlyConfigured`). Set a long random value.
- **Client IP** (`core/ratelimit.client_ip`): `X-Forwarded-For` is read from the RIGHT and only
  through proxies listed in `TRUSTED_PROXY_CIDRS` (default `127.0.0.1/32,::1/128,10.0.0.0/8,
  172.16.0.0/12,192.168.0.0/16` — the Next.js server and the Docker network). A browser-supplied
  left-most entry is never believed.
- **Rate limits** (shared across workers, fixed 60 s window, `429 {"error":"rate_limited"}`):
  `/api/intent` and `/api/explain` `RATE_LIMIT_PER_MINUTE` (30); `/api/build` and `/api/upgrade`
  `BUILD_RATE_LIMIT_PER_MINUTE` (40, each endpoint counted separately); failed admin logins
  `ADMIN_FAIL_LIMIT_PER_MINUTE` (10 per IP, then 429 for the rest of the minute).
  `/api/health` is never limited.
- **Admin auth**: the raw `ADMIN_TOKEN` is accepted only in the `x-admin-token` header. The
  `fy_admin` cookie holds a signed session: `<expiryUnixSeconds>.<hex HMAC-SHA256(key=ADMIN_TOKEN,
  msg="fy-admin:" + expiryUnixSeconds)>`, accepted while unexpired (constant-time compare).
  Empty or `change-me` token = admin disabled. `POST /api/admin/match` also requires
  `Content-Type: application/json`; an unknown `offerId` is `404 {"error":"not_found"}`.
- **Shared cache**: `CACHES["default"]` is a PostgreSQL table (`django_cache`, created by
  migration 0008 and by `manage.py createcachetable`): the `/api/explain` and `/api/intent` LLM
  answer caches and the Steam pacing stamp. `CACHES["local"]` is per process.
- **Shared counters** (`core_sharedcounter`, migration 0009, `core/counters.py`): rate-limit
  windows (`rl:<scope>:<ip>`), the Steam live-lookup cap (`rl:steam:global`) and
  `catalog:version`. Each update is ONE statement (`INSERT ... ON CONFLICT DO UPDATE ... RETURNING
  n`; an ended window restarts at 1 in the same statement), instead of the 7-8 round trips of
  `cache.add` + `cache.incr`. Ended windows are deleted at most every 10 min per process; the
  version row has no expiry, so no cache culling can drop it.
- **Catalog**: each worker keeps its catalog in memory, checks `catalog:version` at most every 5 s
  and, while one thread rebuilds, the others keep serving the previous catalog. **Rule: every
  command or view that changes products, offers or matches bumps the version** (`torob_prices`,
  `seed`, `seed_sample_offers`, `crawl`, `match`, admin match; `prune_snapshots` only touches
  history, which is not cached). Since only offer expiry is time-dependent, the TTL runs until the
  next valid offer expires (+1 s), capped at `CATALOG_TTL_MAX_S` (600) and at least 5 s. Each
  gunicorn worker builds its catalog at start (`post_worker_init` in `gunicorn.conf.py`).
  `/api/meta` `stats.products` and `/api/about` come from the catalog / are cached per catalog
  build (no COUNTs per hit).
- **Build result cache**: `run_build` keeps up to `BUILD_CACHE_SIZE` (256; 0 = off) results per
  process, keyed by the catalog build, the data-file stamps, `FPS_ERROR_MARGIN`, the validated
  input and the resolved games/apps. `explainToken` is signed per response, never cached.
  `/api/build/alternatives` is not cached.
- **Requests**: duplicate ids in `games` / `apps` are dropped (first wins), never rejected. Bodies
  over 64 KB -> `413 {"error":"too_large"}`; unknown paths -> `404 {"error":"not_found"}`; any
  unhandled error -> `500 {"error":"server"}` (JSON, never HTML). Responses are gzip-compressed when
  the client sends `Accept-Encoding: gzip`.
- **Swap-a-part errors** (`/api/build/custom`, `/api/build/alternatives`): `400 {"error":"invalid",
  "reason":<code>,"part":<category|null>}`; codes `unknown`, `unpriced`, `unusable`, `missing`,
  `below-limits` (the request's RAM / VRAM / SSD / vendor limits, now also checked for the given
  parts), `incompatible` (`part` = the part that breaks it: `motherboard`, `psu`, `cooler`, `case`).
  Schema errors stay `400 {"error":"invalid"}`.
- **Upgrade**: GPU candidates obey the selected apps' hard limits (min VRAM, required vendor —
  `generator.hard_constraints`); when the current RAM is below an app's `ramGb` every result
  carries a «رم فعلی (...) ... کم است» warning. Games-only upgrades are unchanged.
- **Offer validity** is the same for every shop: in stock, price > 0, seen within
  `OFFER_MAX_AGE_HOURS` (336 = 14 days) — sample shops included. Only the `estimated` pseudo-shop
  (`seed_sample_offers --only-generic`, MSRP-based prices flagged `isEstimated`) never expires.
  `/api/parts/<id>` lists no expired offer (each row has `lastSeenAt`), `/api/meta` `stats`
  counts valid offers and the shops that have them.
- **`GET /api/health`**: `200 {"ok":true,"db":true,"newestPriceAt":<iso|null>,"priceAgeHours":
  <number|null>,"stale":<bool>,"pricedProducts":<int>,"totalProducts":<int>,"coverage":<0..1>,
  "coverageLow":<bool>,"oldestValidPriceAt":<iso|null>,"oldestValidPriceAgeHours":<number|null>}`
  (`stale` = no real price or older than 48 h; `totalProducts` = products whose chip/CPU is not
  legacy, `pricedProducts` = those with a valid real offer, `coverageLow` = coverage <
  `PRICE_COVERAGE_MIN` (0.75); `oldestValid*` = the oldest real offer still in use) or
  `503 {"ok":false,"db":false}`. Three aggregate queries + the last `PriceRun` (`lastPriceRun`,
  see "Price service"), no auth (compose healthcheck uses it).
- **Part history** (`/api/parts/<id>` `history`): the daily in-stock minimum per local
  (Asia/Tehran) day over 30 days, aggregated in SQL on `(product, taken_at)`; the first point is
  the price in effect at the window start (the last snapshot before it, if in stock). Migration
  0010 copied the offer's product into old snapshots that had none.
- **Part rows** (`cards[].parts[]`, `results[].parts[]`) carry `offerTitle`: the chosen real
  listing's title, `null` for sample/estimated prices. `GET /api/parts?q=` searches product
  names (trimmed, max 80 chars, case-insensitive substring, Persian/Arabic digits and ي/ى/ك
  normalised on both sides).
- **Upgrade**: an unknown `cpuId` / `gpuChipId` is `400 {"error":"invalid"}` (validated against
  `data/cpus.json` / `data/gpu-chips.json`, the same files `/api/meta` lists).
- **LLM**: intent answers are cached for 1 day (shared cache, key = sha256 of the normalised text +
  the prompt files' stamps + model). Circuit breaker per process: after `LLM_BREAKER_FAILURES` (3)
  consecutive failed calls the LLM is skipped for `LLM_BREAKER_OPEN_S` (60 s) and the rules /
  template fallback answers at once. One overall wall-clock deadline per call (12 s;
  `LLM_MAX_CONCURRENCY` worker threads, default 8); every failure is logged with status, latency and error class (never the key or the
  prompt). The intent prompt is rebuilt when games/tiers/apps JSON change; the LLM's
  `budgetToman` / `targetFps` are rounded and clamped to the request schema ranges. A template
  explain answer (all cards failed the number guard) is cached for 10 minutes.
- **Steam live lookup**: one 3 s deadline covers pacing, both requests and reading; responses
  over 2 MB are abandoned while streaming; the 20/min cap is global (shared counter) and is checked
  only after the 30-day search cache (cache hits cost no quota); a cached search hit whose details
  never arrived fetches only the details.
- **Logging**: everything to stdout, level `DJANGO_LOG_LEVEL` (INFO); one access line per request
  (request id, client IP; `LOG_FORMAT=json` for JSON lines — see "Observability").
- **Docker**: the image installs `requirements.txt` only and runs as the unprivileged `app` user.
- **gunicorn** (`gunicorn.conf.py`, used by the Dockerfile CMD and the compose command):
  `WEB_CONCURRENCY` workers (4) x `GUNICORN_THREADS` (4, gthread), `GUNICORN_TIMEOUT` (60),
  `GUNICORN_MAX_REQUESTS` (1000) + `GUNICORN_MAX_REQUESTS_JITTER` (100), heartbeat in `/dev/shm`,
  request log from the middleware as before, catalog warm-up per worker. Builds are CPU-bound
  (GIL), so processes, not threads, add throughput.
- **Database connections**: psycopg pool per process (`psycopg[pool]`, `CONN_MAX_AGE=0`):
  `DB_POOL_MIN_SIZE` (1 for commands; `GUNICORN_THREADS` under gunicorn, opened at worker start),
  `DB_POOL_MAX_SIZE` (`GUNICORN_THREADS` + 2 = 6), `DB_POOL_TIMEOUT_S` (10);
  keep `WEB_CONCURRENCY x DB_POOL_MAX_SIZE` well under `max_connections` (100). `DB_POOL=0` turns
  it off. `DB_CONNECT_TIMEOUT_S` (5) and `DB_STATEMENT_TIMEOUT_MS` (5000; 0 = off — compose runs
  `migrate` with 0).
- **Optional**: `DJANGO_BEHIND_HTTPS_PROXY=1` (only behind a TLS proxy that sets
  `X-Forwarded-Proto`) enables `SECURE_PROXY_SSL_HEADER` and secure session/CSRF cookies.

## Edge proxy, price service, backups, observability, HTTP caching (2026-11-28, second pass)

### Edge proxy and the client IP

- **The bypass that existed**: compose published `web:3000` directly, and Next.js passes a
  browser-sent `X-Forwarded-For` on unchanged (SSR fetches via `src/lib/forwarded.ts`, `/api/*`
  via the rewrite proxy). Django trusts the web container (`TRUSTED_PROXY_CIDRS`), so a forged
  header became the client IP: 45 `/api/build` requests through `:3000` with a different forged
  `X-Forwarded-For` each all answered 200, while 45 with the same value got 429 after 40.
- **Now**: compose service `edge` (Caddy, `caddy/Caddyfile`) is the only published HTTP entry
  point (`${HTTP_PORT:-80}`, `${HTTPS_PORT:-443}`; `SITE_ADDRESS` `:80` = plain HTTP, a domain =
  automatic HTTPS). It OVERWRITES `X-Forwarded-For` and `X-Real-IP` with its peer address
  (`header_up X-Forwarded-For {remote_host}`); `web`, `api` and `db` are bound to 127.0.0.1
  only. `forwarded.ts` forwards only the right-most hop (never the client-written left part); the
  admin login throttle uses the same hop. Chain: browser -> edge -> web (172.x, trusted) -> api:
  Django reads the right-most untrusted entry = the address the edge saw.
- **Production rule**: publish only `edge`. If a CDN / load balancer sits in front of Caddy,
  configure Caddy's `trusted_proxies` (otherwise that proxy's address becomes every client's
  IP). On Docker Desktop the edge sees the Docker gateway (172.x, trusted) instead of the browser,
  so all clients share the web container's bucket — never a client-chosen one; Linux hosts pass
  the real address. Plain `next dev` -> API on localhost: everything is loopback / gateway, one
  local bucket.
- Tests: `tests/test_proxy_chain.py`, `tests/forwarded.test.ts` (vitest).

### Price service (`prices`) and the run record

- `manage.py price_scheduler` (compose service `prices`, same image as `api`,
  `restart: unless-stopped`) is the only price refresher. Daily at
  `PRICE_REFRESH_AT` (09:00, Asia/Tehran) it runs, as child processes logging to stdout,
  `torob_prices --delay-ms $PRICE_DELAY_MS --size 100 --retries 2 --retry-wait-min $PRICE_RETRY_WAIT_MIN --trigger schedule`
  (defaults 180000 and 60: one search every 3 min, ~3 h),
  then `prune_snapshots` (only after exit 0 or 4), then `price_age --max-hours 48`. A failed step is
  logged; the scheduler carries on.
- **Catch-up**: decided once at start — only when the last refresh is older than 24 h, after
  `PRICE_CATCHUP_DELAY_S` (120 s; re-checked after the delay). Last refresh = the newest of the last
  `PriceRun` with exit 0/4 and the newest real offer's `last_seen_at` (the fallback while no
  `PriceRun` exists). A daily run is skipped when a refresh finished less than
  `PRICE_MIN_GAP_HOURS` (6; 0 = never skip) ago: Torob throttles an IP that searched within the
  last hour or so. The rules are pure functions in `core/price_schedule.py`.
- **Run lock**: `torob_prices` takes `pg_try_advisory_lock(0x746F726F62)` (session level) before
  anything else; a second concurrent run exits **5** with `ANOTHER RUN IS IN PROGRESS ...` on stderr,
  without contacting Torob and without a `PriceRun` row.
- **Exit codes of `torob_prices`**: 0 ok; 4 too many failed searches (found prices written);
  5 locked out; 1 crashed (exception text in `PriceRun.note`); 143 stopped by SIGTERM
  (`docker compose stop prices` forwards it to the running child; `stop_grace_period: 30s`).
- **`PriceRun`** (migration `0011_pricerun`): `started_at, finished_at, trigger (schedule|manual),
  searches, failed, missed, created, updated, pruned (stale torob offers removed), exit_code, note`.
  Created when the run starts, completed in a `finally` — failed runs are recorded too. Dry runs
  write none. `exit_code` null + no `finished_at` = running (or killed hard).
- `GET /api/health` -> `lastPriceRun: {id, startedAt, finishedAt|null, trigger, searches, failed,
  missed, created, updated, pruned, exitCode|null, note, running} | null` (one more query).
- `GET /api/admin/price-runs?offset=&limit=` (admin auth like the other admin endpoints) ->
  `{rows: [same objects, newest first], total, offset, limit}`.
- Operate: `docker compose logs -f prices` (start-up line `catch-up decision: last refresh ... ->
  no catch-up | RUN in 120 s`, then `waiting: next daily run at ...`);
  `docker compose exec prices python manage.py price_scheduler --check` prints the same decisions
  and exits. A manual run: `docker compose exec prices python manage.py torob_prices --delay-ms 180000
  --retries 2 --retry-wait-min 60` (exits 5 while the scheduled run holds the lock).
- The service needs an Iranian IP (Torob); it never calls Steam.

### Backups (`backup`)

- Compose service `backup` (`postgres:17-alpine`, the db's major version): `backup/pg-backup.sh`
  dumps `pg_dump -Fc --no-owner` daily at `BACKUP_AT` (03:30, TZ Asia/Tehran) into
  `${BACKUP_DIR:-./backups}` as `frameyab-YYYYmmdd-HHMMSS.dump` (a `.partial` file renamed when
  complete) and keeps the newest `BACKUP_KEEP` (14). On start it dumps at once when the newest file
  is older than 24 h. Each run logs one line (`OK <file> (<bytes>, <s>)` or `FAILED: ...`):
  `docker compose logs backup`. Manual dump: `docker compose exec backup pg-backup.sh now`.
  `backups/` is git-ignored.
- **Restore** (tested 2026-11-28: dump restored into a scratch database, row counts and the
  newest offer time identical):

  ```bash
  # 1. check the file into a scratch database first
  docker compose exec backup createdb frameyab_restore
  docker compose exec backup pg_restore --no-owner --exit-on-error -d frameyab_restore /backups/<file>.dump
  docker compose exec backup psql -d frameyab_restore -c "select count(*) from core_offer"
  # 2. replace the live database (stop everything that writes to it)
  docker compose stop api prices web
  docker compose exec backup dropdb frameyab
  docker compose exec backup psql -d postgres -c "ALTER DATABASE frameyab_restore RENAME TO frameyab"
  docker compose start api prices web
  ```

  (Or `createdb frameyab` + `pg_restore ... -d frameyab` instead of the rename.) Restoring an
  older dump than the code's migrations is fine: `api` runs `migrate` at start.

### Observability

- **Request id**: an incoming `X-Request-ID` is kept when it survives sanitising
  (`[A-Za-z0-9._:-]`, max 64 chars), otherwise a uuid4 hex is generated; it is returned in the
  `X-Request-ID` response header and stamped on every log record of the request (`core/logfmt.py`,
  `[<id>]` in the plain format, `requestId` in JSON). Caddy does not set one; Next.js passes the
  browser's header through the `/api/*` rewrite.
- **Access log**: one line per request from `core.middleware.RequestLogMiddleware`:
  `GET /api/parts 200 37ms ip=198.51.100.20` (method, path without the query string, status,
  duration ms, client IP = the rate limiter's `client_ip`, request id in the prefix);
  `/api/health` at DEBUG only.
- **`LOG_FORMAT=json`**: every log line (Django, the scheduler, gunicorn's own lines) becomes one
  JSON object: `ts, level, logger, msg, requestId`, plus `method, path, status, durationMs,
  clientIp` on access lines and `exc` on exceptions. Default: human-readable. The plain text the
  management commands print (`torob_prices` progress) stays text.
- **LLM**: answered calls log `llm call ok: model=... latency_ms=... prompt_tokens=...
  completion_tokens=... total_tokens=...` at INFO (from the response's `usage`; `-` when absent).
  Never the prompt or the reply.
- **Sentry (optional)**: `SENTRY_DSN` set AND `pip install sentry-sdk` (not in requirements.txt;
  add it to the image yourself) -> `sentry_sdk.init(..., send_default_pii=False)`,
  `SENTRY_ENVIRONMENT` (production), `SENTRY_TRACES_SAMPLE_RATE` (0). DSN set without the package:
  one warning on stderr, nothing else.
- **No `/metrics` endpoint**: gunicorn runs several worker processes, and in-process counters
  would each show one worker's share. Derive rates / latencies / status mixes from the access log
  (`LOG_FORMAT=json` makes it machine-readable) and freshness from `/api/health`.

### HTTP caching of the public GETs

- `/api/meta`, `/api/filters`, `/api/parts`, `/api/parts/<id>`, `/api/about` (`core/httpcache.py`):
  weak `ETag` computed BEFORE the view from the code stamp (backend .py files), `data/*.json` stamps,
  the shared catalog version + the catalog's next offer expiry, the path, the sorted query and —
  for `/api/parts` and `/api/parts/<id>` (history, price change) — the Asia/Tehran day.
  `Cache-Control: public, max-age=60, stale-while-revalidate=300`, `Vary: Accept-Encoding`.
  A matching `If-None-Match` (weak comparison, lists, `*`) -> `304` without building the payload.
  Weak tags because the bytes differ with and without gzip: `GZipMiddleware` leaves `W/` tags
  alone, so one tag serves both encodings. Only 200 answers get the headers.
- Admin lists `/api/admin/unmatched`, `/api/admin/unknown-games` (and `/api/admin/price-runs`):
  `?offset=` (>= 0) `&limit=` (default 100, max 200, clamped; non-integer -> 400) and the answer
  carries `total`, `offset`, `limit` next to `rows`.

### Price change (`/api/parts/<id>`, `/api/parts`)

- Part page: `priceChange: {d7: {fromToman, pct} | null, d30: {...} | null}` — the current cheapest
  valid price (`product.best.priceToman`) against the in-stock daily minimum of the latest local
  (Asia/Tehran) day on or before today−7 / today−30 that has a snapshot; `pct` 1 decimal, negative =
  cheaper now; null when no snapshot is that old or there is no current price.
- Parts list items: `change30Pct: number | null` (same rule, 30 days, against the item's
  `priceToman`) and `offerTitle: string | null` (the cheapest valid offer's real listing title from
  the in-memory catalog — the same value as the build part rows' `offerTitle`; null for
  sample/estimated prices). The list costs 3 queries whatever the page size (count, page, one
  `DISTINCT ON` query for the page's history) plus the catalog-version check.

## Intentional divergences from the TS backend

Documented behavior differences (everything else passed a side-by-side JSON parity gate):

- `Offer.id`/`PriceSnapshot.id`: Prisma `cuid()` → `uuid4().hex` (opaque ids either way).
- RAM kit regex `"16gb x 2"`: the TS code read a nonexistent regex group (`km2[3]` → NaN);
  the port implements the evident intent (`count × size`). Labeled titles unaffected.
- `decodeURIComponent` (throws on bad `%`) → `urllib.parse.unquote` (lenient) in sitemap filters.
- Pydantic strict mode rejects JSON `80.0` for an int field where zod's `Number.isInteger`
  accepted it; real clients always send ints.
- FNV-1a iterates UTF-16 code units in TS vs Python code points — identical for the
  BMP-only strings used (Persian/Latin titles after normalization).
- Price-exact-tie ordering can differ (SQLite insertion order vs Postgres pk order);
  the deterministic seed never produces exact ties.
- LLM client: official `openai` SDK → equivalent raw `chat/completions` call via httpx
  (same temperature/timeout/JSON-extraction semantics; never raises).
