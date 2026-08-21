import logging
import time
from datetime import datetime

logger = logging.getLogger(__name__)


class RequestLoggingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start_time = time.time()

        is_auth_path = "/auth/" in request.path
        try:
            body_preview = (
                "<hidden: auth endpoint>"
                if is_auth_path
                else (
                    request.body[:500].decode("utf-8", errors="replace")
                    if request.body
                    else ""
                )
            )
        except Exception:
            body_preview = "<unreadable>"

        logger.debug(
            ">>> REQUEST  %s %s | IP=%s | Content-Type=%s | Body=%s",
            request.method,
            request.build_absolute_uri(),
            request.META.get("REMOTE_ADDR"),
            request.headers.get("Content-Type", ""),
            body_preview,
        )

        response = self.get_response(request)

        elapsed = time.time() - start_time
        logger.debug(
            "<<< RESPONSE %s %s | status=%s | %.3fs",
            request.method,
            request.path,
            response.status_code,
            elapsed,
        )

        if response.status_code >= 400:
            logger.warning(
                "HTTP %s on %s %s (%.3fs)",
                response.status_code,
                request.method,
                request.path,
                elapsed,
            )

        return response
