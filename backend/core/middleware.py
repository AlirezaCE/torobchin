"""Request id + access log, and the 413 guard.

RequestLogMiddleware (outermost):
- request id: an incoming `X-Request-ID` (sanitised: [A-Za-z0-9._:-], max 64
  chars) or a new uuid4 hex; returned in the `X-Request-ID` response header
  and attached to every log record written while the request runs.
- ONE access line per request: method, path (no query string — it can carry
  user text), status, duration ms, client IP (the same value the rate limiter
  uses: core.ratelimit.client_ip) and the request id. With LOG_FORMAT=json the
  same values are separate keys (method, path, status, durationMs, clientIp,
  requestId). The health check is logged at DEBUG only."""
import logging
import time

from django.core.exceptions import RequestDataTooBig
from django.http import JsonResponse

from core.logfmt import new_request_id, reset_request_id, sanitize_request_id, set_request_id
from core.ratelimit import client_ip

logger = logging.getLogger("core.request")

_QUIET_PATHS = {"/api/health"}
REQUEST_ID_HEADER = "X-Request-ID"


class RequestLogMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        rid = sanitize_request_id(request.headers.get(REQUEST_ID_HEADER)) or new_request_id()
        request.request_id = rid
        token = set_request_id(rid)
        t0 = time.monotonic()
        try:
            response = self.get_response(request)
            response[REQUEST_ID_HEADER] = rid
            ms = round((time.monotonic() - t0) * 1000)
            ip = client_ip(request)
            level = logging.DEBUG if request.path in _QUIET_PATHS else logging.INFO
            logger.log(
                level, "%s %s %s %dms ip=%s",
                request.method, request.path, response.status_code, ms, ip,
                extra={"fields": {
                    "method": request.method, "path": request.path, "status": response.status_code,
                    "durationMs": ms, "clientIp": ip, "requestId": rid,
                }},
            )
            return response
        finally:
            reset_request_id(token)


class RequestTooLargeMiddleware:
    """A request body over DATA_UPLOAD_MAX_MEMORY_SIZE (64 KB) is answered with
    413 {"error":"too_large"} before any view runs (Django would raise
    RequestDataTooBig inside the view, which the views turned into a 500)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method in ("POST", "PUT", "PATCH"):
            try:
                request.body  # read once (cached on the request); raises past the limit
            except RequestDataTooBig:
                return JsonResponse({"error": "too_large"}, status=413)
        return self.get_response(request)
