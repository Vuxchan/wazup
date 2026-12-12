import json
import logging
import re
import socket
import sys
import time
from contextvars import ContextVar
from datetime import datetime, timezone
from uuid import uuid4

from prometheus_client import Counter, Histogram

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
access_logger = logging.getLogger("wazup.access")

HTTP_REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "route", "status"])
HTTP_DURATION = Histogram("http_request_duration_seconds", "HTTP request duration", ["method", "route"])

# Probes and scrapes run every few seconds: they would drown the real traffic
IGNORED_PATHS = {"/healthz", "/readyz", "/metrics"}
KNOWN_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"}
VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
POD = socket.gethostname()  # the pod name on Kubernetes


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "pod": POD,
            "request_id": request_id_var.get(),
            **getattr(record, "fields", {}),
        }
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False, default=str)


def setup_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)

    # uvicorn installs its own plain-text handlers: send its logs to ours
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers.clear()
        logging.getLogger(name).propagate = True
    # ObservabilityMiddleware writes the access log instead
    logging.getLogger("uvicorn.access").disabled = True


class ObservabilityMiddleware:
    """Request id, RED metrics and one access log line per HTTP request."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] in IGNORED_PATHS:
            return await self.app(scope, receive, send)

        received_id = dict(scope["headers"]).get(b"x-request-id", b"").decode("latin-1")
        request_id = received_id if VALID_REQUEST_ID.fullmatch(received_id) else uuid4().hex
        # Not reset afterwards: uvicorn logs unhandled errors later in this same context
        request_id_var.set(request_id)

        path = scope["path"]
        status = 500
        start = time.perf_counter()

        async def send_with_request_id(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [*message.get("headers", []), (b"x-request-id", request_id.encode())]
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            duration = time.perf_counter() - start
            method = scope["method"] if scope["method"] in KNOWN_METHODS else "OTHER"
            # The template ("/users/{id}"), never the real path: one time series per UUID would kill Prometheus
            # FastAPI keeps the template with the routers' prefixes in its own part of the scope
            matched = scope.get("fastapi", {}).get("effective_route_context") or scope.get("route")
            route = getattr(matched, "path", "unmatched")
            HTTP_REQUESTS.labels(method, route, status).inc()
            HTTP_DURATION.labels(method, route).observe(duration)
            access_logger.info("request", extra={"fields": {
                "method": method,
                "route": route,
                "path": path,
                "status": status,
                "duration_ms": round(duration * 1000, 1),
            }})
