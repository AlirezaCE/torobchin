"""Port of src/lib/llm/client.ts — httpx-based OpenAI-compatible chat client.

Leave LLM_API_KEY (or LLM_MODEL) empty to run without LLM: every LLM function
then returns None immediately and rules/templates are used. chat_json never
raises to callers.

Every call has ONE overall wall-clock deadline (timeout_ms): the HTTP call runs
on a small worker pool and the caller stops waiting when the deadline passes,
however slowly the server drips its answer. Failures are logged with status,
latency and error class only, answered calls (INFO) with latency and the
token usage the server reports — never the API key, the prompt or the reply.

Circuit breaker (per process): after LLM_BREAKER_FAILURES (3) consecutive
failed calls (HTTP error, network error, timeout) the LLM is skipped for
LLM_BREAKER_OPEN_S (60) seconds — chat_json returns None at once and callers
use their rules/template fallback instead of waiting 12 s per request. The
first call after the pause is a trial: success closes the breaker, a failure
opens it again. A reply that arrives but is not valid JSON does not count.
The lazy client / executor creation is guarded by a lock (gthread workers)."""
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

import httpx

from core.env import env_num, env_str

logger = logging.getLogger(__name__)

LLM_API_KEY = env_str("LLM_API_KEY")
LLM_MODEL = env_str("LLM_MODEL")
LLM_BASE_URL = env_str("LLM_BASE_URL")

llm_enabled = bool(LLM_API_KEY and LLM_MODEL)

_MAX_WORKERS = int(env_num("LLM_MAX_CONCURRENCY", 8)) if env_num("LLM_MAX_CONCURRENCY", 8) >= 1 else 8
_MAX_RESPONSE_BYTES = 1_000_000

_client: httpx.Client | None = None
_executor: ThreadPoolExecutor | None = None
_init_lock = threading.Lock()


def _breaker_failures() -> int:
    v = env_num("LLM_BREAKER_FAILURES", 3)
    return int(v) if (v == v and 1 <= v < 1000) else 3


def _breaker_open_s() -> float:
    v = env_num("LLM_BREAKER_OPEN_S", 60)
    return v if (v == v and 0 < v < 86400) else 60.0


class _Breaker:
    def __init__(self):
        self._lock = threading.Lock()
        self.failures = 0
        self.open_until = 0.0

    def allow(self) -> bool:
        with self._lock:
            return time.monotonic() >= self.open_until

    def success(self) -> None:
        with self._lock:
            self.failures = 0
            self.open_until = 0.0

    def failure(self) -> None:
        with self._lock:
            self.failures += 1
            if self.failures >= _breaker_failures():
                self.open_until = time.monotonic() + _breaker_open_s()
                self.failures = 0
                logger.warning("llm circuit breaker open for %.0fs", _breaker_open_s())

    def reset(self) -> None:
        self.success()


breaker = _Breaker()


class LlmHttpError(Exception):
    def __init__(self, status: int):
        super().__init__(f"http {status}")
        self.status = status


def get_client() -> httpx.Client | None:
    global _client
    if not llm_enabled:
        return None
    if _client is None:
        with _init_lock:
            if _client is None:
                _client = httpx.Client(timeout=12.0)
    return _client


def _get_executor() -> ThreadPoolExecutor:
    global _executor
    if _executor is None:
        with _init_lock:
            if _executor is None:
                _executor = ThreadPoolExecutor(max_workers=_MAX_WORKERS, thread_name_prefix="llm")
    return _executor


def _post(c: httpx.Client, system: str, user: str, timeout_s: float, deadline: float) -> tuple[str, dict | None]:
    """The HTTP call (runs on the pool). Returns (reply text, `usage` object of
    the answer or None)."""
    base = (LLM_BASE_URL or "https://api.openai.com/v1").rstrip("/")
    with c.stream(
        "POST",
        f"{base}/chat/completions",
        headers={"Authorization": f"Bearer {LLM_API_KEY}"},
        json={
            "model": LLM_MODEL,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        },
        timeout=timeout_s,
    ) as res:
        if res.status_code >= 400:
            raise LlmHttpError(res.status_code)
        body = bytearray()
        for chunk in res.iter_bytes():
            body += chunk
            if len(body) > _MAX_RESPONSE_BYTES:
                raise ValueError("response too large")
            if time.monotonic() > deadline:
                raise TimeoutError("deadline passed while reading")
    data = json.loads(bytes(body))
    usage = data.get("usage") if isinstance(data, dict) else None
    return data["choices"][0]["message"]["content"] or "", usage if isinstance(usage, dict) else None


def chat_json(system: str, user: str, timeout_ms: int = 12000):
    """Call the model, extract the first {...} block from the reply text and
    json.loads it. Returns None on any error/timeout. Never throws."""
    c = get_client()
    if c is None:
        return None
    if not breaker.allow():
        return None  # the LLM failed repeatedly just now: fall back at once
    timeout_s = max(0.1, timeout_ms / 1000)
    t0 = time.monotonic()
    deadline = t0 + timeout_s
    future = None
    try:
        future = _get_executor().submit(_post, c, system, user, timeout_s, deadline)
        text, usage = future.result(timeout=timeout_s)
    except FutureTimeout:
        future.cancel()  # not started yet -> never runs
        _log_failure(t0, None, "DeadlineExceeded")
        breaker.failure()
        return None
    except LlmHttpError as e:
        _log_failure(t0, e.status, type(e).__name__)
        breaker.failure()
        return None
    except Exception as e:
        _log_failure(t0, None, type(e).__name__)
        breaker.failure()
        return None
    breaker.success()
    _log_success(t0, usage)
    try:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end <= start:
            _log_failure(t0, 200, "NoJsonInReply")
            return None
        return json.loads(text[start:end + 1])
    except Exception as e:
        _log_failure(t0, 200, type(e).__name__)
        return None


def _tokens(usage: dict | None, key: str):
    v = (usage or {}).get(key)
    return v if isinstance(v, int) and not isinstance(v, bool) else "-"


def _log_success(t0: float, usage: dict | None) -> None:
    """Duration + token usage of an answered call (never the prompt or reply)."""
    logger.info(
        "llm call ok: model=%s latency_ms=%d prompt_tokens=%s completion_tokens=%s total_tokens=%s",
        LLM_MODEL, (time.monotonic() - t0) * 1000,
        _tokens(usage, "prompt_tokens"), _tokens(usage, "completion_tokens"), _tokens(usage, "total_tokens"),
    )


def _log_failure(t0: float, status, error: str) -> None:
    logger.warning(
        "llm call failed: model=%s status=%s latency_ms=%d error=%s",
        LLM_MODEL, status if status is not None else "-", (time.monotonic() - t0) * 1000, error,
    )
