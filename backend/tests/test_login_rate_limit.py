from __future__ import annotations

from kanban_backend.rate_limit import (
    FailureLimiter,
    login_failures_by_email,
    login_failures_by_ip,
)

from .conftest import register


def _login(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_too_many_failures_for_one_account_are_throttled(client):
    register(client, "Alice", "alice@example.com", password="correct-horse")
    for _ in range(login_failures_by_email.max_failures):
        assert _login(client, "alice@example.com", "wrong").status_code == 401

    blocked = _login(client, "Alice@Example.com", "wrong")
    assert blocked.status_code == 429
    assert blocked.json() == {"message": "Too many failed sign-in attempts - try again later", "status": 429}
    assert 0 < int(blocked.headers["Retry-After"]) <= 15 * 60

    # Even the right password waits - otherwise guessing could carry on.
    assert _login(client, "alice@example.com", "correct-horse").status_code == 429


def test_a_successful_login_clears_the_account_count(client):
    register(client, "Alice", "alice@example.com", password="correct-horse")
    for _ in range(login_failures_by_email.max_failures - 1):
        _login(client, "alice@example.com", "wrong")
    assert _login(client, "alice@example.com", "correct-horse").status_code == 200
    for _ in range(login_failures_by_email.max_failures - 1):
        assert _login(client, "alice@example.com", "wrong").status_code == 401


def test_one_source_trying_many_accounts_is_throttled(client):
    for i in range(login_failures_by_ip.max_failures):
        assert _login(client, f"user{i}@example.com", "guess").status_code == 401
    assert _login(client, "someone-else@example.com", "guess").status_code == 429


def test_other_accounts_are_unaffected_by_one_being_throttled(client):
    register(client, "Bob", "bob@example.com", password="bobs-password")
    for _ in range(login_failures_by_email.max_failures):
        _login(client, "alice@example.com", "wrong")
    assert _login(client, "bob@example.com", "bobs-password").status_code == 200


def test_limiter_window_expires():
    now = [1000.0]
    limiter = FailureLimiter(max_failures=2, window_seconds=60, clock=lambda: now[0])
    limiter.record_failure("k")
    now[0] += 30
    limiter.record_failure("k")
    assert limiter.retry_after("k") == 30  # until the first failure ages out
    now[0] += 30
    assert limiter.retry_after("k") == 0
    limiter.record_failure("k")
    assert limiter.retry_after("k") > 0
