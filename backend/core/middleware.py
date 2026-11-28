"""One INFO line per API request: method, path (no query string — it can carry
user text), status and latency. The health check is logged at DEBUG only."""
import logging
import time

from django.core.exceptions import RequestDataTooBig
from django.http import JsonResponse

logger = logging.getLogger("core.request")

_QUIET_PATHS = {"/api/health"}


class RequestLogMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        t0 = time.monotonic()
        response = self.get_response(request)
        ms = (time.monotonic() - t0) * 1000
        level = logging.DEBUG if request.path in _QUIET_PATHS else logging.INFO
        logger.log(level, "%s %s %s %.0fms", request.method, request.path, response.status_code, ms)
        return response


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
