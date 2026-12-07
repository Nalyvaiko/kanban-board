from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from kanban_backend.main import app

TRACE_ID = re.compile(r"[0-9a-f]{32}")


@pytest.fixture()
def crash_route():
    def boom():
        raise RuntimeError("secret internal detail")

    app.router.add_api_route("/api/_test/boom", boom, methods=["GET"])
    yield
    app.router.routes.pop()


def test_every_response_carries_a_trace_id(client, admin):
    for response in (
        client.get("/api/health"),
        client.get("/api/projects", headers=admin["headers"]),
        client.get("/api/projects"),  # 401
        client.get("/api/no-such-route"),  # 404
    ):
        assert TRACE_ID.fullmatch(response.headers["X-Trace-Id"]), response.headers


def test_each_request_gets_its_own_trace_id(client):
    first = client.get("/api/health").headers["X-Trace-Id"]
    second = client.get("/api/health").headers["X-Trace-Id"]
    assert first != second


def test_unhandled_error_is_json_with_the_trace_id_and_no_internals(client, crash_route):
    with TestClient(app, raise_server_exceptions=False) as crash_client:
        response = crash_client.get("/api/_test/boom")
    assert response.status_code == 500
    body = response.json()
    assert body["message"] == "Something went wrong on our side"
    assert body["status"] == 500
    assert TRACE_ID.fullmatch(body["traceId"])
    assert response.headers["X-Trace-Id"] == body["traceId"]
    assert "secret internal detail" not in response.text
