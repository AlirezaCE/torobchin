"""Plain Django views replacing the 8 Next.js API routes (+3 new endpoints for
the rewired server pages). Error contract: 400 {"error":"invalid"},
404 {"error":"not_found"}, 429 {"error":"rate_limited"}, 500 {"error":"server"}."""
import hashlib
import hmac
import json
import logging
import re
import secrets
import time

from django.conf import settings
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Q
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from pydantic import ValidationError

from core.datafiles import data_stamp, read_data
from core.domain.catalog import (
    bump_catalog_version, get_catalog, get_filter_options, get_part_detail, iso_z, newest_real_price,
    parse_parts_query, price_coverage, query_products,
)
from core.domain.recommend import run_build
from core.domain.upgrade import UnknownPartId, run_upgrade
from core.env import env_str
from core.httpcache import public_cache
from core.explain_token import make_explain_token, read_explain_token
from core.llm.explain import llm_explain
from core.llm.intent import llm_parse_intent_cached
from core.llm.client import llm_enabled
from core.intent.rules import parse_intent_rules
from core.matching.detect import detect_category
from core.matching.match import suggest_candidates
from core.models import Offer, PriceRun, PriceSnapshot, Product
from core.ratelimit import failures_exceeded, is_rate_limited, record_failure
from core.domain.custom import InvalidParts, run_alternatives, run_custom
from core.schemas import (
    AdminMatchBody, AlternativesRequest, BuildRequest, CustomBuildRequest, ExplainRequest, IntentText, UpgradeRequest,
)

logger = logging.getLogger(__name__)

_DUMP = {"ensure_ascii": False}

# LLM explanations for the same facts are cached for 1 day (temperature is 0,
# so the answer would be the same anyway).
EXPLAIN_CACHE_SECONDS = 60 * 60 * 24
# A template answer (every LLM card failed the number guard) is cached briefly,
# so replaying the same token does not call the LLM again and again.
EXPLAIN_TEMPLATE_CACHE_SECONDS = 60 * 10

ADMIN_COOKIE = "fy_admin"
ADMIN_FAIL_SCOPE = "adminfail"
_ADMIN_COOKIE_RE = re.compile(r"([0-9]{1,12})\.([0-9a-f]{64})")

# /api/build/alternatives + /api/build/custom share one counter
# (BUILD_RATE_LIMIT_PER_MINUTE), separate from /api/build's
SWAP_SCOPE = "swap"

# /api/health: prices older than this are "stale" (torob_prices runs daily)
PRICE_STALE_HOURS = 48


def _normalize_numbers(obj):
    """JS has one number type: JSON.stringify(110.0) is "110". Emit integral
    floats as ints so the wire format matches the old backend byte-for-byte."""
    if isinstance(obj, float):
        return int(obj) if obj.is_integer() and abs(obj) < 2 ** 53 else obj
    if isinstance(obj, dict):
        return {k: _normalize_numbers(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_normalize_numbers(v) for v in obj]
    return obj


def _ok(data) -> JsonResponse:
    return JsonResponse(_normalize_numbers(data), json_dumps_params=_DUMP)


def _invalid() -> JsonResponse:
    return JsonResponse({"error": "invalid"}, status=400, json_dumps_params=_DUMP)


def _server() -> JsonResponse:
    return JsonResponse({"error": "server"}, status=500, json_dumps_params=_DUMP)


def _not_found() -> JsonResponse:
    return JsonResponse({"error": "not_found"}, status=404, json_dumps_params=_DUMP)


def _invalid_parts(e: InvalidParts) -> JsonResponse:
    """400 with the machine-readable reason of core.domain.custom.InvalidParts:
    {"error": "invalid", "reason": "<code>", "part": "<category>|null"}."""
    return JsonResponse(
        {"error": "invalid", "reason": e.reason, "part": e.part}, status=400, json_dumps_params=_DUMP,
    )


def handler404(request, exception=None):
    """Unknown paths: JSON, never Django's HTML page."""
    return _not_found()


def handler500(request):
    return _server()


def _rate_limited() -> JsonResponse:
    return JsonResponse({"error": "rate_limited"}, status=429, json_dumps_params=_DUMP)


def _admin_hidden() -> JsonResponse:
    # wrong/missing admin token -> pretend the endpoint does not exist
    return JsonResponse({"error": "invalid"}, status=404, json_dumps_params=_DUMP)


def admin_cookie_value(token: str, expires_at: int) -> str:
    """The signed fy_admin session value the Next.js login sets:
    `<expiryUnixSeconds>.<hex HMAC-SHA256(key=ADMIN_TOKEN, msg="fy-admin:<expiry>")>`."""
    mac = hmac.new(token.encode("utf-8"), f"fy-admin:{expires_at}".encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{expires_at}.{mac}"


def _admin_cookie_state(value: str, token: str) -> str:
    """"ok" | "expired" (genuine but old: a normal logout-by-time, not counted
    as a failed attempt) | "bad" (malformed or wrong signature)."""
    m = _ADMIN_COOKIE_RE.fullmatch(value or "")
    if m is None:
        return "bad"
    expected = admin_cookie_value(token, int(m.group(1)))
    if not secrets.compare_digest(value.encode("utf-8"), expected.encode("utf-8")):
        return "bad"
    return "ok" if int(m.group(1)) > time.time() else "expired"


def _admin_gate(request):
    """None if the request is an authenticated admin request, else the response
    to return. Accepted: the raw ADMIN_TOKEN in the x-admin-token header
    (server-to-server) or a valid, unexpired signed fy_admin cookie (browser).
    Never from the URL; constant-time comparisons. Failed attempts are counted
    per client IP; at ADMIN_FAIL_LIMIT_PER_MINUTE the answer becomes 429."""
    expected = env_str("ADMIN_TOKEN")
    if not expected or expected == "change-me":
        return _admin_hidden()  # admin is disabled until a real token is configured
    if failures_exceeded(request, ADMIN_FAIL_SCOPE, settings.ADMIN_FAIL_LIMIT_PER_MINUTE):
        return _rate_limited()
    header = request.headers.get("x-admin-token") or ""
    cookie = request.COOKIES.get(ADMIN_COOKIE) or ""
    if header and secrets.compare_digest(header.encode("utf-8"), expected.encode("utf-8")):
        return None
    cookie_state = _admin_cookie_state(cookie, expected) if cookie else None
    if cookie_state == "ok":
        return None
    if header or cookie_state == "bad":
        record_failure(request, ADMIN_FAIL_SCOPE)
        logger.warning("admin auth failed (%s)", "header" if header else "cookie")
    return _admin_hidden()


def _body(request):
    try:
        return json.loads(request.body or b"null")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None  # TS: req.json().catch(() => null)


def _post_only(view):
    def wrapped(request):
        if request.method != "POST":
            return HttpResponse(status=405)
        return view(request)

    return wrapped


@csrf_exempt
@_post_only
def api_build(request):
    try:
        if is_rate_limited(request, "build", settings.BUILD_RATE_LIMIT_PER_MINUTE):
            return _rate_limited()
        parsed = BuildRequest.model_validate(_body(request))
        data = run_build(parsed.model_dump())
        data["explainToken"] = make_explain_token(
            "build", _normalize_numbers([c["facts"] for c in data["cards"]])
        )
        return _ok(data)
    except ValidationError:
        return _invalid()
    except Exception:
        logger.exception("api_build failed")
        return _server()


@csrf_exempt
@_post_only
def api_build_alternatives(request):
    """Parts that can replace one part of a build (swap-a-part panel)."""
    try:
        if is_rate_limited(request, SWAP_SCOPE, settings.BUILD_RATE_LIMIT_PER_MINUTE):
            return _rate_limited()
        parsed = AlternativesRequest.model_validate(_body(request))
        return _ok(run_alternatives(parsed.request.model_dump(), parsed.parts.model_dump(), parsed.category))
    except ValidationError:
        return _invalid()
    except InvalidParts as e:
        return _invalid_parts(e)
    except Exception:
        logger.exception("api_build_alternatives failed")
        return _server()


@csrf_exempt
@_post_only
def api_build_custom(request):
    """A build from explicit parts -> one «سیستم شخصی‌سازی‌شده» card."""
    try:
        if is_rate_limited(request, SWAP_SCOPE, settings.BUILD_RATE_LIMIT_PER_MINUTE):
            return _rate_limited()
        parsed = CustomBuildRequest.model_validate(_body(request))
        data = run_custom(parsed.request.model_dump(), parsed.parts.model_dump())
        data["explainToken"] = make_explain_token("build", _normalize_numbers([data["card"]["facts"]]))
        return _ok(data)
    except ValidationError:
        return _invalid()
    except InvalidParts as e:
        return _invalid_parts(e)
    except Exception:
        logger.exception("api_build_custom failed")
        return _server()


@csrf_exempt
@_post_only
def api_upgrade(request):
    try:
        if is_rate_limited(request, "upgrade", settings.BUILD_RATE_LIMIT_PER_MINUTE):
            return _rate_limited()
        parsed = UpgradeRequest.model_validate(_body(request))
        data = run_upgrade(parsed.model_dump())
        data["explainToken"] = make_explain_token(
            "upgrade", _normalize_numbers([r["facts"] for r in data["results"]])
        )
        return _ok(data)
    except (ValidationError, UnknownPartId):
        return _invalid()
    except Exception:
        logger.exception("api_upgrade failed")
        return _server()


def _curated_approximations(game_ids: list[str]) -> list[dict]:
    """Approximation entries for curated tiered games the user picked (their FPS
    numbers come from a demand tier, not their own benchmarks)."""
    from core.domain.workloads import game_records

    tiered = {g["id"]: g for g in game_records() if "tier" in g}
    out = []
    for gid in game_ids:
        rec = tiered.get(gid)
        if rec is not None:
            out.append({"title": rec["nameFa"], "gameId": gid, "tier": rec["tier"], "source": "curated"})
    return out


def _resolve_unknowns(unknowns: list[dict]) -> tuple[list[str], list[dict]]:
    """Live-resolve at most 2 LLM unknown titles via Steam.
    Falls back to the LLM's own tier guess; a title with neither is dropped.
    Titles that do NOT resolve are counted in UnknownGameTitle (admin report)
    so frequent ones get curated by hand. Never raises."""
    from django.utils import timezone as tz

    from core.models import UnknownGameTitle
    from core.requirements.steam import resolve_unknown_game

    def _count_unknown(title: str) -> None:
        try:
            key = " ".join(title.lower().split())[:120]
            if not key:
                return
            now = tz.now()
            # atomic: concurrent requests never lose a count
            if UnknownGameTitle.objects.filter(pk=key).update(count=F("count") + 1, last_seen_at=now):
                return
            try:
                with transaction.atomic():
                    UnknownGameTitle.objects.create(pk=key, count=1, last_seen_at=now)
            except IntegrityError:  # created by a concurrent request in between
                UnknownGameTitle.objects.filter(pk=key).update(count=F("count") + 1, last_seen_at=now)
        except Exception:
            logger.exception("unknown-title counter failed")  # never break intent

    ids: list[str] = []
    approx: list[dict] = []
    for u in unknowns[:2]:
        hit = None
        try:
            hit = resolve_unknown_game(u["title"])
        except Exception:
            logger.exception("steam live lookup failed")
        if hit is not None:
            ids.append(hit["gameId"])
            approx.append({"title": u["title"], "gameId": hit["gameId"], "tier": hit["tier"], "source": "steam"})
        else:
            _count_unknown(u["title"])
            if u.get("tier"):
                ids.append(u["tier"])
                approx.append({"title": u["title"], "gameId": u["tier"], "tier": u["tier"], "source": "llm"})
    return ids, approx


@csrf_exempt
@_post_only
def api_intent(request):
    try:
        if is_rate_limited(request, "intent"):
            return _rate_limited()
        parsed = IntentText.model_validate(_body(request))
        text = parsed.text
        rules = parse_intent_rules(text)
        llm = llm_parse_intent_cached(text) if llm_enabled else None

        merged_budget = llm["budgetToman"] if (llm is not None and llm["budgetToman"] is not None) else rules["budgetToman"]
        merged_games = (llm["games"] if (llm is not None and len(llm["games"]) > 0) else rules["games"])
        merged_unknown = (llm["unknownGames"] if llm is not None else [])
        merged_apps = (llm["apps"] if (llm is not None and len(llm["apps"]) > 0) else rules.get("apps", []))
        merged_resolution = llm["resolution"] if (llm is not None and llm["resolution"] is not None) else rules["resolution"]
        merged_target = llm["targetFps"] if (llm is not None and llm["targetFps"] is not None) else rules["targetFps"]
        merged_ram32 = llm["ram32"] if llm is not None else rules["ram32"]
        merged_mode = llm["mode"] if llm is not None else rules["mode"]

        # unknown titles -> steam-<id> (or the tier as a fallback), max 3 games total
        extra_ids, unknown_approx = _resolve_unknowns(merged_unknown)
        all_games: list[str] = []
        for gid in [*merged_games, *extra_ids]:
            if gid not in all_games:
                all_games.append(gid)
        all_games = all_games[:3]
        all_apps: list[str] = []
        for aid in merged_apps:
            if aid not in all_apps:
                all_apps.append(aid)
        all_apps = all_apps[:3]
        approximations = _curated_approximations(all_games) + unknown_approx

        # what the system is for (home form step 1). Daily = no game and no
        # software named, but an everyday-jobs request («کارهای روزمره»).
        wants_daily = bool(llm["daily"]) if llm is not None else rules.get("usage") == "daily"
        if not all_games and not all_apps:
            usage = "daily" if (wants_daily or rules.get("usage") == "daily") else None
        elif all_games and not all_apps:
            usage = "gaming"
        elif all_apps and not all_games:
            usage = "work"
        else:
            usage = None  # old combined requests (games + software)

        # G4: no silent substitution — if we understood no workload, say so
        missing = []
        if merged_budget is None:
            missing.append("budget")
        if not all_games and not all_apps and usage != "daily":
            missing.append("workload")

        if missing:
            # We return everything else we understood, so the page can pre-fill
            # the form and ask only for what is missing.
            return _ok({
                "ok": False,
                "missing": missing,
                "partial": {
                    "usage": usage,
                    "games": all_games[:3],
                    "apps": all_apps[:3],
                    "resolution": merged_resolution,
                    "targetFps": merged_target,
                    "ram32": merged_ram32,
                    "mode": merged_mode,
                    "approximations": approximations,
                },
            })

        return _ok({
            "ok": True,
            "parsed": {
                "usage": usage,
                "budgetToman": merged_budget,
                "games": all_games[:3],
                "apps": all_apps[:3],
                "resolution": merged_resolution or "1080p",
                "targetFps": merged_target,
                "ram32": merged_ram32,
                "mode": merged_mode,
            },
            "approximations": approximations,
            "method": "llm" if llm is not None else "rules",
        })
    except ValidationError:
        return _invalid()
    except Exception:
        logger.exception("api_intent failed")
        return _server()


@csrf_exempt
@_post_only
def api_explain(request):
    try:
        if is_rate_limited(request, "explain"):
            return _rate_limited()
        parsed = ExplainRequest.model_validate(_body(request))
        data = read_explain_token(parsed.token)
        if data is None or data["kind"] != parsed.kind:
            return _invalid()
        facts = data["facts"]

        key_src = json.dumps(facts, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        cache_key = "explain:" + hashlib.sha256(key_src.encode("utf-8")).hexdigest()
        cached = cache.get(cache_key)
        if cached is not None:
            return _ok(cached)

        result = llm_explain(facts)
        if result is None:
            return _ok({"cards": [], "method": "template"})
        if result["cards"]:
            cache.set(cache_key, result, EXPLAIN_CACHE_SECONDS)
        else:
            # every card failed the number guard: replays get the template answer
            # for a while instead of another LLM call
            cache.set(cache_key, result, EXPLAIN_TEMPLATE_CACHE_SECONDS)
        return _ok(result)
    except ValidationError:
        return _invalid()
    except Exception:
        logger.exception("api_explain failed")
        return _server()


@public_cache()
def api_meta(request):
    try:
        from core.domain.workloads import meta as workload_meta

        games_meta = workload_meta()
        cpus = [
            {"id": c["id"], "name": c["name"], "brand": c["brand"], "legacy": c["legacy"]}
            for c in read_data("cpus.json")
        ]
        gpu_chips = [
            {"id": c["id"], "name": c["name"], "vendor": c["vendor"], "legacy": c["legacy"]}
            for c in read_data("gpu-chips.json")
        ]
        return _ok({
            "games": games_meta["games"],
            "gameTiers": games_meta["gameTiers"],
            "apps": games_meta.get("apps", []),
            "appLevels": games_meta.get("appLevels", []),
            "cpus": cpus,
            "gpuChips": gpu_chips,
            # valid offers only (in stock, priced, not expired) and the shops that have them
            "stats": _catalog_stats(),
        })
    except Exception:
        logger.exception("api_meta failed")
        return _server()


def _catalog_stats() -> dict:
    catalog = get_catalog()
    status = catalog["dataStatus"]
    # productCount = every Product row (the catalog holds them all) — no COUNT(*) per call
    return {"shops": status["shops"], "offers": status["offers"], "products": catalog["productCount"]}


def api_health(request):
    """Liveness + price freshness for the compose healthcheck and monitoring.
    Three aggregate queries, no auth, not rate limited. `newestPriceAt` = the
    most recent sighting of a real (non-sample) offer; the coverage fields catch
    a refresh that keeps a few prices fresh while most of the catalog expires."""
    try:
        newest, age_hours = newest_real_price()
        cov = price_coverage()
        last_run = PriceRun.objects.order_by("-started_at", "-pk").first()
    except Exception:
        logger.exception("api_health: database query failed")
        return JsonResponse({"ok": False, "db": False}, status=503)
    return JsonResponse({
        "ok": True,
        "db": True,
        "newestPriceAt": iso_z(newest) if newest else None,
        "priceAgeHours": age_hours,
        "stale": age_hours is None or age_hours > PRICE_STALE_HOURS,
        # coverage: products with a valid real price / products that should have one
        "pricedProducts": cov["priced"],
        "totalProducts": cov["total"],
        "coverage": cov["coverage"],
        "coverageLow": cov["low"],
        # the oldest real price still in use (expires at OFFER_MAX_AGE_HOURS)
        "oldestValidPriceAt": iso_z(cov["oldest"]) if cov["oldest"] else None,
        "oldestValidPriceAgeHours": cov["oldestAgeHours"],
        # the newest torob_prices run (any outcome), null before the first one
        "lastPriceRun": _price_run_dict(last_run) if last_run else None,
    })


def _price_run_dict(r: PriceRun) -> dict:
    return {
        "id": r.id,
        "startedAt": iso_z(r.started_at),
        "finishedAt": iso_z(r.finished_at) if r.finished_at else None,
        "trigger": r.trigger,
        "searches": r.searches,
        "failed": r.failed,
        "missed": r.missed,
        "created": r.created,
        "updated": r.updated,
        "pruned": r.pruned,
        # 0 ok, 4 too many failed searches (found prices written), 1 crashed,
        # 143 stopped; null = still running (or killed hard)
        "exitCode": r.exit_code,
        "note": r.note,
        "running": r.exit_code is None and r.finished_at is None,
    }


ADMIN_PAGE_DEFAULT = 100
ADMIN_PAGE_MAX = 200


def _page_params(request) -> tuple[int, int] | None:
    """?offset=&limit= of the admin lists: offset >= 0, limit 1..200 (default
    100; larger values are clamped). None = not an integer (-> 400)."""
    try:
        offset = int(request.GET.get("offset") or 0)
        limit = int(request.GET.get("limit") or ADMIN_PAGE_DEFAULT)
    except ValueError:
        return None
    return max(0, offset), min(ADMIN_PAGE_MAX, max(1, limit))


def api_admin_price_runs(request):
    """GET /api/admin/price-runs?offset=&limit= — torob_prices runs, newest first."""
    try:
        denied = _admin_gate(request)
        if denied is not None:
            return denied
        page = _page_params(request)
        if page is None:
            return _invalid()
        offset, limit = page
        qs = PriceRun.objects.order_by("-started_at", "-pk")
        return _ok({
            "rows": [_price_run_dict(r) for r in qs[offset:offset + limit]],
            "total": qs.count(),
            "offset": offset,
            "limit": limit,
        })
    except Exception:
        logger.exception("api_admin_price_runs failed")
        return _server()


@public_cache(day_bucket=True)
def api_parts(request):
    try:
        category = request.GET.get("category")
        if not category:
            return _invalid()
        sp = {k: v for k, v in request.GET.items()}
        q = parse_parts_query(category, sp)
        return _ok(query_products(q))
    except Exception:
        logger.exception("api_parts failed")
        return _server()


@public_cache(day_bucket=True)
def api_part_detail(request, pid: str):
    try:
        detail = get_part_detail(pid)
        if detail is None:
            return _not_found()
        return _ok(detail)
    except Exception:
        logger.exception("api_part_detail failed")
        return _server()


@csrf_exempt
@_post_only
def api_admin_match(request):
    try:
        denied = _admin_gate(request)
        if denied is not None:
            return denied
        if request.content_type != "application/json":
            # CSRF defence in depth (the cookie is SameSite=strict too): a
            # cross-site <form> cannot send application/json without CORS
            return _invalid()
        parsed = AdminMatchBody.model_validate(_body(request))
        offer_id = parsed.offerId
        product_id = parsed.productId
        if parsed.ignore:
            offer = Offer.objects.filter(id=offer_id).first()
            if offer is None:
                return _not_found()
            with transaction.atomic():
                offer.product = None
                offer.match_method = "ignored"
                offer.match_confidence = 1
                offer.save(update_fields=["product", "match_method", "match_confidence"])
                # its observed prices are no longer prices of that product
                PriceSnapshot.objects.filter(offer=offer).update(product=None)
        elif product_id:
            if not Product.objects.filter(id=product_id).exists():
                return _invalid()
            offer = Offer.objects.filter(id=offer_id).first()
            if offer is None:
                return _not_found()
            with transaction.atomic():
                offer.product_id = product_id
                offer.match_method = "manual"
                offer.match_confidence = 1
                offer.save(update_fields=["product_id", "match_method", "match_confidence"])
                Product.objects.filter(id=product_id).update(needs_review=False)
                PriceSnapshot.objects.filter(offer=offer).update(product_id=product_id)
        else:
            return _invalid()
        bump_catalog_version()
        return _ok({"ok": True})
    except ValidationError:
        return _invalid()
    except Exception:
        logger.exception("api_admin_match failed")
        return _server()


# --- new endpoints for the rewired Next.js server pages (Phase G1) ---

@public_cache()
def api_filters(request):
    try:
        category = request.GET.get("category")
        if not category:
            return _invalid()
        return _ok(get_filter_options(category))
    except Exception:
        logger.exception("api_filters failed")
        return _server()


# /api/about: (catalog generation, eval-results.json stamp) -> payload. Every
# write to offers/products/shops bumps the catalog version (a new generation),
# so the six COUNTs run once per catalog instead of once per hit.
_about_cache: dict = {"key": None, "data": None}


def _eval_stamp():
    try:
        return data_stamp("eval-results.json")
    except OSError:
        return None


@public_cache()
def api_about(request):
    try:
        key = (get_catalog()["gen"], _eval_stamp())
        cached = _about_cache
        if cached["key"] == key and cached["data"] is not None:
            return _ok(cached["data"])
        data = _about_payload()
        _about_cache.update(key=key, data=data)
        return _ok(data)
    except Exception:
        logger.exception("api_about failed")
        return _server()


def _about_payload() -> dict:
    offers = Offer.objects.count()
    matched = Offer.objects.filter(product_id__isnull=False).count()
    needs_review = Offer.objects.filter(
        Q(product_id__isnull=True) & ~Q(match_method="ignored") | Q(product__needs_review=True)
    ).count()
    last_crawl = Offer.objects.order_by("-last_seen_at").values_list("last_seen_at", flat=True).first()
    products_by_category = (
        Product.objects.values("category").annotate(n=Count("id")).order_by("category")
    )
    try:
        eval_results = read_data("eval-results.json")
    except Exception:
        eval_results = {}
    return {
        # price sources that actually hold offers (disabled sample shops are not counted)
        "shops": Offer.objects.values("shop_id").distinct().count(),
        "offers": offers,
        "matched": matched,
        "needsReview": needs_review,
        "lastCrawl": iso_z(last_crawl) if last_crawl else None,
        "productsByCategory": [{"category": r["category"], "count": r["n"]} for r in products_by_category],
        "evalResults": eval_results,
    }


def api_admin_unmatched(request):
    try:
        denied = _admin_gate(request)
        if denied is not None:
            return denied
        page = _page_params(request)
        if page is None:
            return _invalid()
        offset, limit = page
        pending = (
            Offer.objects
            .select_related("shop", "product")
            .filter(
                Q(product_id__isnull=True) & ~Q(match_method="ignored") | Q(product__needs_review=True)
            )
            .order_by("-last_seen_at", "pk")
        )
        total = pending.count()
        offers = pending[offset:offset + limit]
        # products of each category are loaded once, not once per offer
        by_category: dict[str, list] = {}

        def products_of(category: str) -> list:
            if category not in by_category:
                by_category[category] = list(
                    Product.objects.filter(category=category).values("id", "name").order_by("pk")
                )
            return by_category[category]

        rows = []
        for o in offers:
            category = detect_category(o.title)
            rows.append({
                "id": o.id,
                "title": o.title,
                "shopName": o.shop.name,
                "priceToman": o.price_toman,
                "current": o.product.name if o.product else None,
                "matchMethod": o.match_method,
                "candidates": (
                    [] if category == "other"
                    else suggest_candidates(o.title, category, products=products_of(category))
                ),
            })
        return _ok({"rows": rows, "total": total, "offset": offset, "limit": limit})
    except Exception:
        logger.exception("api_admin_unmatched failed")
        return _server()


def api_admin_unknown_games(request):
    """Frequent unknown game titles (LLM-validated English, no IP / raw text)
    so they can be curated into games.json by hand."""
    try:
        denied = _admin_gate(request)
        if denied is not None:
            return denied
        from core.models import UnknownGameTitle

        page = _page_params(request)
        if page is None:
            return _invalid()
        offset, limit = page
        qs = UnknownGameTitle.objects.order_by("-count", "pk")
        rows = qs[offset:offset + limit]
        return _ok({
            "rows": [
                {"title": r.title, "count": r.count, "lastSeen": r.last_seen_at.isoformat()}
                for r in rows
            ],
            "total": qs.count(),
            "offset": offset,
            "limit": limit,
        })
    except Exception:
        logger.exception("api_admin_unknown_games failed")
        return _server()
