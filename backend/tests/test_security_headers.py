from __future__ import annotations

from kanban_backend.security_headers import SECURITY_HEADERS


def _assert_security_headers(response) -> None:
    for name, value in SECURITY_HEADERS.items():
        assert response.headers.get(name) == value, name


def test_success_responses_carry_security_headers(client, admin):
    _assert_security_headers(client.get("/api/health"))
    _assert_security_headers(client.get("/api/projects", headers=admin["headers"]))


def test_error_responses_carry_security_headers(client):
    _assert_security_headers(client.get("/api/projects"))  # 401
    _assert_security_headers(client.get("/api/no-such-route"))  # 404


def test_frame_embedding_is_denied(client):
    assert client.get("/api/health").headers["X-Frame-Options"] == "DENY"
