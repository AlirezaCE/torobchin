"""I5 + I6 (2026-11-28): request id, access log, JSON logs, LLM success log;
ETag / Cache-Control / 304 on the public GETs; admin list pagination."""
import json
import logging

import pytest
from django.test import Client, override_settings

from core import logfmt
from core.domain import catalog as catalog_mod
from core.models import UnknownGameTitle
from test_api_smoke import _fresh_cache, seeded  # noqa: F401  (pytest fixtures)

GPU = "gpu--generic--rtx-4060--reference"


# --- I5: request id + access log ---------------------------------------------

def test_request_id_generated_and_echoed(seeded):
    res = Client().get("/api/health")
    rid = res["X-Request-ID"]
    assert len(rid) == 32 and all(ch in "0123456789abcdef" for ch in rid)
    assert Client().get("/api/health")["X-Request-ID"] != rid


def test_incoming_request_id_is_sanitised_and_capped(seeded):
    c = Client()
    assert c.get("/api/health", HTTP_X_REQUEST_ID="abc-123.X:y_z")["X-Request-ID"] == "abc-123.X:y_z"
    # log injection / odd characters are dropped
    assert c.get("/api/health", HTTP_X_REQUEST_ID="ab c\r\nINFO forged<>")["X-Request-ID"] == "abcINFOforged"
    assert len(c.get("/api/health", HTTP_X_REQUEST_ID="x" * 500)["X-Request-ID"]) == 64
    # nothing usable left -> a fresh id
    assert len(c.get("/api/health", HTTP_X_REQUEST_ID="<<>>")["X-Request-ID"]) == 32


def test_sanitize_request_id():
    assert logfmt.sanitize_request_id(None) is None
    assert logfmt.sanitize_request_id("") is None
    assert logfmt.sanitize_request_id(" a b ") == "ab"


@override_settings(TRUSTED_PROXY_CIDRS=["127.0.0.1/32", "172.16.0.0/12"])
def test_access_log_line_fields(seeded, caplog):
    with caplog.at_level(logging.INFO, logger="core.request"):
        res = Client(REMOTE_ADDR="172.18.0.4").get(
            "/api/meta?secret=text", HTTP_X_FORWARDED_FOR="198.51.100.20", HTTP_X_REQUEST_ID="req-1",
        )
    assert res.status_code == 200
    recs = [r for r in caplog.records if r.name == "core.request"]
    assert len(recs) == 1
    r = recs[0]
    assert r.fields == {
        "method": "GET", "path": "/api/meta", "status": 200, "durationMs": r.fields["durationMs"],
        "clientIp": "198.51.100.20", "requestId": "req-1",
    }
    assert isinstance(r.fields["durationMs"], int)
    msg = r.getMessage()
    # the request id is the [..] prefix of the plain format (record.request_id)
    assert msg.startswith("GET /api/meta 200 ") and msg.endswith("ip=198.51.100.20")
    assert "secret" not in msg  # never the query string


def test_log_records_inside_a_request_carry_its_id(seeded, caplog, monkeypatch):
    from core import views

    def boom():
        raise RuntimeError("x")

    monkeypatch.setattr(views, "_catalog_stats", boom)
    filt = logfmt.RequestIdFilter()
    with caplog.at_level(logging.INFO):
        Client().get("/api/meta", HTTP_X_REQUEST_ID="trace-7")
    errs = [r for r in caplog.records if r.name == "core.views"]
    assert errs and filt.filter(errs[0]) and errs[0].request_id == "trace-7"
    # outside a request
    rec = logging.LogRecord("x", logging.INFO, __file__, 1, "m", None, None)
    filt.filter(rec)
    assert rec.request_id == "-"


def test_json_formatter_one_object_per_line():
    fmt = logfmt.JsonFormatter()
    rec = logging.LogRecord("core.request", logging.INFO, __file__, 1, "GET %s", ("/api/meta",), None)
    rec.request_id = "r1"
    rec.fields = {"status": 200, "clientIp": "1.2.3.4"}
    line = fmt.format(rec)
    assert "\n" not in line
    obj = json.loads(line)
    assert obj["msg"] == "GET /api/meta" and obj["level"] == "INFO" and obj["logger"] == "core.request"
    assert obj["requestId"] == "r1" and obj["status"] == 200 and obj["clientIp"] == "1.2.3.4"
    assert obj["ts"].endswith("+00:00")
    try:
        raise ValueError("bad")
    except ValueError:
        import sys

        rec2 = logging.LogRecord("x", logging.ERROR, __file__, 1, "oops", None, sys.exc_info())
    assert "ValueError: bad" in json.loads(fmt.format(rec2))["exc"]


def test_logging_config_switch():
    assert logfmt.logging_config("INFO", "json")["formatters"]["main"] == {"()": "core.logfmt.JsonFormatter"}
    assert "request_id" in logfmt.logging_config("INFO", "plain")["formatters"]["main"]["format"]


def test_llm_success_logs_duration_and_tokens(monkeypatch, caplog):
    from core.llm import client

    monkeypatch.setattr(client, "get_client", lambda: object())
    monkeypatch.setattr(
        client, "_post",
        lambda *a, **k: ('{"ok": 1}', {"prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150}),
    )
    client.breaker.reset()
    with caplog.at_level(logging.INFO, logger="core.llm.client"):
        assert client.chat_json("s", "u", timeout_ms=2000) == {"ok": 1}
    msg = [r.getMessage() for r in caplog.records if "llm call ok" in r.getMessage()][0]
    assert "prompt_tokens=120" in msg and "completion_tokens=30" in msg and "total_tokens=150" in msg
    assert "latency_ms=" in msg
    # a server without usage data
    monkeypatch.setattr(client, "_post", lambda *a, **k: ('{"ok": 1}', None))
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="core.llm.client"):
        client.chat_json("s", "u", timeout_ms=2000)
    assert "total_tokens=-" in caplog.text


# --- I6: HTTP caching ---------------------------------------------------------

PUBLIC = ["/api/meta", "/api/filters?category=gpu", "/api/parts?category=gpu", f"/api/parts/{GPU}", "/api/about"]


@pytest.mark.parametrize("url", PUBLIC)
def test_etag_stable_and_304(seeded, url):
    c = Client()
    a = c.get(url)
    b = c.get(url)
    assert a.status_code == 200
    etag = a["ETag"]
    assert etag.startswith('W/"') and etag == b["ETag"]
    assert a["Cache-Control"] == "public, max-age=60, stale-while-revalidate=300"
    assert "Accept-Encoding" in a["Vary"]
    nm = c.get(url, HTTP_IF_NONE_MATCH=etag)
    assert nm.status_code == 304 and nm.content == b""
    assert nm["ETag"] == etag and "Accept-Encoding" in nm["Vary"]
    # the strong form and a list both match (weak comparison)
    assert c.get(url, HTTP_IF_NONE_MATCH=etag[2:]).status_code == 304
    assert c.get(url, HTTP_IF_NONE_MATCH=f'"nope", {etag}').status_code == 304
    assert c.get(url, HTTP_IF_NONE_MATCH='W/"nope"').status_code == 200


def test_etag_changes_on_catalog_version_bump(seeded):
    c = Client()
    before = c.get("/api/meta")["ETag"]
    catalog_mod.bump_catalog_version()
    after = c.get("/api/meta")
    assert after["ETag"] != before
    assert c.get("/api/meta", HTTP_IF_NONE_MATCH=before).status_code == 200


def test_etag_depends_on_the_normalised_query(seeded):
    c = Client()
    a = c.get("/api/parts?category=gpu&sort=price_asc")["ETag"]
    assert c.get("/api/parts?sort=price_asc&category=gpu")["ETag"] == a  # order does not matter
    assert c.get("/api/parts?category=gpu&sort=price_desc")["ETag"] != a


def test_etag_works_with_gzip(seeded):
    c = Client()
    gz = c.get("/api/meta", HTTP_ACCEPT_ENCODING="gzip")
    assert gz["Content-Encoding"] == "gzip"
    plain = c.get("/api/meta")
    assert gz["ETag"] == plain["ETag"]  # weak tag: the same for both encodings
    assert c.get("/api/meta", HTTP_ACCEPT_ENCODING="gzip", HTTP_IF_NONE_MATCH=gz["ETag"]).status_code == 304


def test_day_bucket_in_part_etags(seeded, monkeypatch):
    from datetime import date

    c = Client()
    a = c.get(f"/api/parts/{GPU}")["ETag"]
    monkeypatch.setattr(catalog_mod, "local_today", lambda now=None: date(2030, 1, 1))
    assert c.get(f"/api/parts/{GPU}")["ETag"] != a
    meta = c.get("/api/meta")["ETag"]
    monkeypatch.setattr(catalog_mod, "local_today", lambda now=None: date(2030, 1, 2))
    assert c.get("/api/meta")["ETag"] == meta  # no time-relative values there


def test_errors_and_posts_get_no_cache_headers(seeded):
    c = Client()
    res = c.get("/api/parts/nope")
    assert res.status_code == 404 and "ETag" not in res and "Cache-Control" not in res
    assert "ETag" not in c.get("/api/parts")  # 400 (no category)
    assert "ETag" not in c.get("/api/health")


# --- I6: admin list pagination -----------------------------------------------

def test_admin_unknown_games_paginated(db, monkeypatch):
    from django.utils import timezone

    monkeypatch.setenv("ADMIN_TOKEN", "test-token")
    for i in range(5):
        UnknownGameTitle.objects.create(title=f"game {i}", count=10 - i, last_seen_at=timezone.now())
    c = Client()
    h = {"HTTP_X_ADMIN_TOKEN": "test-token"}
    body = c.get("/api/admin/unknown-games?offset=2&limit=2", **h).json()
    assert body["total"] == 5 and body["offset"] == 2 and body["limit"] == 2
    assert [r["title"] for r in body["rows"]] == ["game 2", "game 3"]
    body = c.get("/api/admin/unknown-games", **h).json()
    assert body["limit"] == 100 and len(body["rows"]) == 5
    assert c.get("/api/admin/unknown-games?limit=1000", **h).json()["limit"] == 200
    assert c.get("/api/admin/unknown-games?offset=-5", **h).json()["offset"] == 0
    assert c.get("/api/admin/unknown-games?offset=x", **h).status_code == 400


def test_admin_unmatched_paginated(seeded, monkeypatch):
    from core.models import Offer, Shop

    monkeypatch.setenv("ADMIN_TOKEN", "test-token")
    shop = Shop.objects.get(id="shop-1")
    for i in range(3):
        Offer.objects.create(url=f"https://a.example/u{i}", shop=shop, title=f"unknown thing {i}",
                             price_toman=1000, in_stock=True)
    c = Client()
    h = {"HTTP_X_ADMIN_TOKEN": "test-token"}
    body = c.get("/api/admin/unmatched?limit=2", **h).json()
    assert body["total"] == 3 and len(body["rows"]) == 2 and body["limit"] == 2
    assert len(c.get("/api/admin/unmatched?offset=2", **h).json()["rows"]) == 1
