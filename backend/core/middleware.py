"""One INFO line per API request: method, path (no query string — it can carry
user text), status and latency. The health check is logged at DEBUG only."""
import logging
import time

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
