import json
import logging
import sys
from uuid import uuid4

from prometheus_client import REGISTRY

from src.core.observability import JsonFormatter
from src.main import app


def count(route, status, method="GET"):
    return REGISTRY.get_sample_value("http_requests_total", {"method": method, "route": route, "status": str(status)}) or 0


def test_paths_with_ids_share_one_series(client):
    route = "/api/v1/conversations/{conversation_id}/messages"
    before = count(route, 401)
    for _ in range(3):
        client.get(f"/api/v1/conversations/{uuid4()}/messages")
    assert count(route, 401) == before + 3


def test_unknown_paths_and_methods_do_not_create_series(client):
    before = count("unmatched", 404)
    client.get(f"/{uuid4()}")
    assert count("unmatched", 404) == before + 1

    client.request(uuid4().hex.upper(), "/api/v1/users/me")
    methods = {s.labels["method"] for m in REGISTRY.collect() if m.name == "http_requests" for s in m.samples}
    assert methods <= {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD", "OTHER"}


def test_probes_are_not_counted(client):
    client.get("/healthz")
    body = client.get("/metrics").text
    assert 'route="/healthz"' not in body
    assert "socketio_connected_clients 0.0" in body


def test_unhandled_error_is_counted_as_500(client):
    @app.get("/boom")
    def boom():
        raise RuntimeError("boom")

    try:
        assert client.get("/boom").status_code == 500
        assert count("/boom", 500) == 1
    finally:
        app.router.routes.pop()


def test_request_id_is_kept_or_generated(client):
    assert client.get("/nope", headers={"X-Request-ID": "abc-123"}).headers["x-request-id"] == "abc-123"
    assert client.get("/nope").headers["x-request-id"]
    for bad in ("a" * 65, 'x" injected'):
        assert client.get("/nope", headers={"X-Request-ID": bad}).headers["x-request-id"] != bad


def test_access_log_line(client, caplog):
    with caplog.at_level(logging.INFO, "wazup.access"):
        client.get("/api/v1/users/search?username=private", headers={"X-Request-ID": "log-test"})
    record = next(r for r in caplog.records if r.name == "wazup.access")
    line = json.loads(JsonFormatter().format(record))
    assert (line["method"], line["route"], line["status"]) == ("GET", "/api/v1/users/search", 401)
    assert "private" not in json.dumps(line)


def test_exception_is_logged_on_one_line():
    try:
        raise ValueError("first\nsecond")
    except ValueError:
        record = logging.LogRecord("t", logging.ERROR, "f", 1, "failed %s", ("x",), sys.exc_info())
    text = JsonFormatter().format(record)
    assert "\n" not in text
    assert json.loads(text)["msg"] == "failed x"
    assert "ValueError" in json.loads(text)["exception"]
