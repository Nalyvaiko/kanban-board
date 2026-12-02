"""Unit tests for the store/seed modules directly, without going through
the HTTP layer.
"""

from __future__ import annotations

import pytest

from kanban_backend import auth
from kanban_backend.seed import (
    DEMO_PASSWORD,
    PRIVATE_DEMO_EMAILS,
    PUBLIC_DEMO_EMAIL,
    lock_private_demo_accounts,
    seed_demo_data,
)
from kanban_backend.store import Store


@pytest.fixture(autouse=True)
def blank_store():
    # Every Store() shares the one database, so start (and leave) it empty.
    Store().reset()
    yield
    Store().reset()


def test_seed_produces_internally_consistent_data():
    db = Store()
    seed_demo_data(db)

    assert len(db.users) >= 4
    assert len(db.projects) == 2

    for task in db.tasks.values():
        assert task.projectId in db.projects
        assert task.boardId in db.boards
        assert task.columnId in db.columns
        assert db.columns[task.columnId].boardId == task.boardId
        if task.assigneeId is not None:
            assert task.assigneeId in db.users
        for label_id in task.labelIds:
            assert label_id in db.labels

    for member in db.members.values():
        assert member.projectId in db.projects
        assert member.userId in db.users

    # Every project has at least one admin.
    for project in db.projects.values():
        admins = [m for m in db.members.values() if m.projectId == project.id and m.role.value == "admin"]
        assert admins, f"{project.name} has no admin"


def _password_ok(db, email, password):
    user = db.find_user_by_email(email)
    return auth.verify_password(password, db.credentials.get(user.id))


def test_only_the_public_read_only_account_uses_the_published_password(monkeypatch):
    monkeypatch.delenv("DEMO_PRIVATE_PASSWORD", raising=False)
    db = Store()
    seed_demo_data(db)

    assert _password_ok(db, PUBLIC_DEMO_EMAIL, DEMO_PASSWORD)
    assert not _password_ok(db, PUBLIC_DEMO_EMAIL, "wrong-password")
    for email in PRIVATE_DEMO_EMAILS:
        assert not _password_ok(db, email, DEMO_PASSWORD), email


def test_private_demo_password_can_be_set_for_test_stacks(monkeypatch):
    monkeypatch.setenv("DEMO_PRIVATE_PASSWORD", "stack-secret")
    db = Store()
    seed_demo_data(db)
    for email in PRIVATE_DEMO_EMAILS:
        assert _password_ok(db, email, "stack-secret"), email


def test_lock_moves_old_seeded_accounts_off_the_published_password(monkeypatch):
    # A database seeded before this change: every account on password123.
    monkeypatch.setenv("DEMO_PRIVATE_PASSWORD", DEMO_PASSWORD)
    db = Store()
    seed_demo_data(db)
    alice = db.find_user_by_email("alice@example.com")
    old_session = auth.issue_token(alice.id, db)

    monkeypatch.delenv("DEMO_PRIVATE_PASSWORD")
    assert sorted(lock_private_demo_accounts(db)) == sorted(PRIVATE_DEMO_EMAILS)

    for email in PRIVATE_DEMO_EMAILS:
        assert not _password_ok(db, email, DEMO_PASSWORD), email
    assert _password_ok(db, PUBLIC_DEMO_EMAIL, DEMO_PASSWORD)
    assert db.tokens.get(old_session) is None  # signed-in sessions ended too

    assert lock_private_demo_accounts(db) == []  # idempotent


def test_lock_leaves_test_stacks_alone(monkeypatch):
    monkeypatch.setenv("DEMO_PRIVATE_PASSWORD", DEMO_PASSWORD)
    db = Store()
    seed_demo_data(db)
    assert lock_private_demo_accounts(db) == []
    assert _password_ok(db, "alice@example.com", DEMO_PASSWORD)


def test_password_hashing_is_salted_and_verifiable():
    hash_a = auth.hash_password("same-password")
    hash_b = auth.hash_password("same-password")
    assert hash_a != hash_b  # different salts
    assert auth.verify_password("same-password", hash_a)
    assert auth.verify_password("same-password", hash_b)
    assert not auth.verify_password("different", hash_a)


def test_store_reset_clears_everything():
    db = Store()
    seed_demo_data(db)
    assert db.users

    db.reset()

    assert not db.users
    assert not db.projects
    assert not db.tasks
    assert not db.tokens
