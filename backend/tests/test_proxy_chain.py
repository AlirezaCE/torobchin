"""I1 (2026-11-28): client IP through the production proxy chain.

browser -> Caddy edge (overwrites X-Forwarded-For with its peer address)
        -> Next.js web (SSR fetches forward only the right-most hop, see
           src/lib/forwarded.ts; the /api/* rewrite passes the header on)
        -> Django (REMOTE_ADDR = the web container, inside the Docker network)

Before the edge existed, Next passed a browser-written X-Forwarded-For on
untouched, so every forged value was a fresh rate-limit bucket."""
import pytest
from django.test import Client, RequestFactory, override_settings

from core.ratelimit import client_ip
from test_api_smoke import BUILD_BODY, _fresh_cache, seeded  # noqa: F401  (pytest fixtures)

DEFAULT_TRUST = ["127.0.0.1/32", "::1/128", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"]
WEB = "172.18.0.4"    # the Next.js container (compose network)
EDGE = "172.18.0.2"   # the Caddy container


def _req(remote, xff=None):
    extra = {"REMOTE_ADDR": remote}
    if xff is not None:
        extra["HTTP_X_FORWARDED_FOR"] = xff
    return RequestFactory().get("/api/meta", **extra)


@override_settings(TRUSTED_PROXY_CIDRS=DEFAULT_TRUST)
def test_edge_chain_yields_the_real_client():
    # SSR fetch: Caddy set XFF to the browser address, Next forwards that hop
    assert client_ip(_req(WEB, "198.51.100.20")) == "198.51.100.20"
    # /api/* rewrite that appends the edge address as its own hop
    assert client_ip(_req(WEB, f"198.51.100.20, {EDGE}")) == "198.51.100.20"
    # an appending proxy in front: forged entries stay on the left, never win
    assert client_ip(_req(WEB, f"6.6.6.6, 7.7.7.7, 198.51.100.20, {EDGE}")) == "198.51.100.20"
    # IPv6 browser
    assert client_ip(_req(WEB, "2001:db8::42")) == "2001:db8::42"


@override_settings(TRUSTED_PROXY_CIDRS=DEFAULT_TRUST)
def test_edge_peer_inside_a_private_range_falls_back_to_the_web_hop():
    # Docker Desktop hands the edge the gateway address (172.x) instead of the
    # browser's: everything is trusted, so the bucket is the web container's —
    # one shared bucket, never a client-chosen one
    assert client_ip(_req(WEB, "172.18.0.1")) == WEB


@override_settings(TRUSTED_PROXY_CIDRS=DEFAULT_TRUST)
def test_next_dev_on_localhost():
    # `next dev` on the host -> API on 127.0.0.1:8000 (Docker Desktop gateway
    # or runserver): the browser is local too -> one local bucket
    assert client_ip(_req("127.0.0.1", "::ffff:127.0.0.1")) == "127.0.0.1"
    assert client_ip(_req("172.21.0.1", "::1")) == "172.21.0.1"
    assert client_ip(_req("127.0.0.1")) == "127.0.0.1"


@override_settings(TRUSTED_PROXY_CIDRS=DEFAULT_TRUST)
def test_direct_untrusted_peer_ignores_any_header():
    # someone reaching the API port directly from outside the Docker network
    assert client_ip(_req("203.0.113.7", "198.51.100.20")) == "203.0.113.7"


@pytest.mark.django_db
@override_settings(TRUSTED_PROXY_CIDRS=DEFAULT_TRUST)
def test_rate_limit_buckets_follow_the_real_client_through_the_edge(seeded, settings):
    settings.BUILD_RATE_LIMIT_PER_MINUTE = 2
    c = Client(REMOTE_ADDR=WEB)

    def build(xff):
        return c.post("/api/build", data=BUILD_BODY, content_type="application/json",
                      HTTP_X_FORWARDED_FOR=xff).status_code

    # the same browser whose forged left part changes on every request (an
    # appending proxy keeps it): still ONE bucket
    codes = [build(f"203.0.113.{i}, 198.51.100.20, {EDGE}") for i in range(1, 4)]
    assert codes == [200, 200, 429]
    # a different real client has its own bucket
    assert build(f"198.51.100.21, {EDGE}") == 200
