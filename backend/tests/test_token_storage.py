from __future__ import annotations

from kanban_backend import auth
from kanban_backend.store import store

from .conftest import auth_header, register


def test_tokens_are_not_stored_in_plain_text(client):
    token = register(client, "Alice", "alice@example.com")["token"]
    assert store.tokens.get(token) is None  # the raw token isn't a key
    assert store.tokens.get(auth.token_key(token)) is not None
    assert token not in str(store.tokens.values())


def test_hashed_token_still_authenticates_and_logs_out(client):
    token = register(client, "Alice", "alice@example.com")["token"]
    me = client.get("/api/auth/me", headers=auth_header(token))
    assert me.json()["email"] == "alice@example.com"

    assert client.post("/api/auth/logout", headers=auth_header(token)).status_code == 204
    assert client.get("/api/auth/me", headers=auth_header(token)).json() is None
    assert store.tokens.get(auth.token_key(token)) is None


def test_session_stored_the_old_way_keeps_working_and_is_upgraded(client):
    user = register(client, "Alice", "alice@example.com")["user"]
    legacy = "legacy-plaintext-token"
    store.tokens[legacy] = user["id"]

    me = client.get("/api/auth/me", headers=auth_header(legacy))
    assert me.json()["email"] == "alice@example.com"
    assert store.tokens.get(legacy) is None  # plaintext copy gone
    assert store.tokens.get(auth.token_key(legacy)) == user["id"]

    # And keeps working once upgraded.
    assert client.get("/api/auth/me", headers=auth_header(legacy)).json()["email"] == "alice@example.com"


def test_revoke_accepts_a_stored_key(client):
    token = register(client, "Alice", "alice@example.com")["token"]
    auth.revoke_token(auth.token_key(token))
    assert client.get("/api/auth/me", headers=auth_header(token)).json() is None


def test_unknown_token_is_rejected(client):
    assert client.get("/api/projects", headers=auth_header("not-a-real-token")).status_code == 401
