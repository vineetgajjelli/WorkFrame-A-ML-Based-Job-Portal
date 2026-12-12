import json
import logging
import time

logger = logging.getLogger("workframe.request")


class RequestMetrics:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = time.monotonic()
        response = self.get_response(request)
        if request.path_info.startswith("/api/"):
            match = request.resolver_match
            logger.info(json.dumps({"event": "request", "method": request.method,
                                    "route": match.route if match else "unmatched",
                                    "status": response.status_code,
                                    "duration_ms": round((time.monotonic() - start) * 1000)}))
        return response
