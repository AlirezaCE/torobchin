"""Port of src/lib/llm/client.ts — httpx-based OpenAI-compatible chat client.

Leave LLM_API_KEY (or LLM_MODEL) empty to run without LLM: every LLM function
then returns None immediately and rules/templates are used. chat_json never
raises to callers.

Every call has ONE overall wall-clock deadline (timeout_ms): the HTTP call runs
on a small worker pool and the caller stops waiting when the deadline passes,
however slowly the server drips its answer. Failures are logged with status,
latency and error class only — never the API key or the prompt."""
import json
import logging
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


class LlmHttpError(Exception):
    def __init__(self, status: int):
        super().__init__(f"http {status}")
        self.status = status


def get_client() -> httpx.Client | None:
    global _client
    if not llm_enabled:
        return None
    if _client is None:
        _client = httpx.Client(timeout=12.0)
    return _client


def _get_executor() -> ThreadPoolExecutor:
    global _executor
    if _executor is None:
        _executor = ThreadPoolExecutor(max_workers=_MAX_WORKERS, thread_name_prefix="llm")
    return _executor


def _post(c: httpx.Client, system: str, user: str, timeout_s: float, deadline: float) -> str:
    """The HTTP call (runs on the pool). Returns the reply text."""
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
    return json.loads(bytes(body))["choices"][0]["message"]["content"] or ""


def chat_json(system: str, user: str, timeout_ms: int = 12000):
    """Call the model, extract the first {...} block from the reply text and
    json.loads it. Returns None on any error/timeout. Never throws."""
    c = get_client()
    if c is None:
        return None
    timeout_s = max(0.1, timeout_ms / 1000)
    t0 = time.monotonic()
    deadline = t0 + timeout_s
    future = None
    try:
        future = _get_executor().submit(_post, c, system, user, timeout_s, deadline)
        text = future.result(timeout=timeout_s)
    except FutureTimeout:
        future.cancel()  # not started yet -> never runs
        _log_failure(t0, None, "DeadlineExceeded")
        return None
    except LlmHttpError as e:
        _log_failure(t0, e.status, type(e).__name__)
        return None
    except Exception as e:
        _log_failure(t0, None, type(e).__name__)
        return None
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


def _log_failure(t0: float, status, error: str) -> None:
    logger.warning(
        "llm call failed: model=%s status=%s latency_ms=%d error=%s",
        LLM_MODEL, status if status is not None else "-", (time.monotonic() - t0) * 1000, error,
    )
