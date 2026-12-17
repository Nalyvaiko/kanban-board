"""List endpoints must return a stable order.

Without ORDER BY, Postgres returns rows in whatever order they happen to
sit on disk, and an UPDATE typically moves a row to the end - so editing a
label or project could make it jump position in its list. SQLite usually
keeps insertion order, which hides the problem in this suite; so besides
checking the order itself, these check the SQL actually asks for one.
"""

from __future__ import annotations

import re
from contextlib import contextmanager

import pytest
from sqlalchemy import event

from kanban_backend.db import engine

from .conftest import register


@contextmanager
def _selects():
    statements: list[str] = []

    def record(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(" ".join(statement.split()))

    event.listen(engine, "before_cursor_execute", record)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", record)


@pytest.fixture()
def project(client, admin):
    h = admin["headers"]
    pid = admin["project"]["id"]
    task = client.post(
        "/api/tasks",
        json={"projectId": pid, "boardId": admin["board"]["id"], "columnId": admin["columns"][0]["id"],
              "title": "T", "assigneeId": admin["user"]["id"]},
        headers=h,
    ).json()
    other = client.post(
        "/api/tasks",
        json={"projectId": pid, "boardId": admin["board"]["id"], "columnId": admin["columns"][0]["id"], "title": "U"},
        headers=h,
    ).json()
    client.post(f"/api/tasks/{task['id']}/relations", json={"relatedTaskId": other["id"], "type": "blocks"}, headers=h)
    client.post(f"/api/tasks/{task['id']}/attachments", files={"file": ("a.txt", b"x", "text/plain")}, headers=h)
    client.post(f"/api/projects/{pid}/invitations", json={"email": "x@example.com", "role": "member"}, headers=h)
    return {"id": pid, "task": task["id"]}


@pytest.mark.parametrize(
    ("path", "table"),
    [
        ("/api/projects", "project"),
        ("/api/projects/{pid}/boards", "board"),
        ("/api/projects/{pid}/members", "project_member"),
        ("/api/projects/{pid}/labels", "label"),
        ("/api/projects/{pid}/tasks", "task"),
        ("/api/projects/{pid}/invitations", "invitation"),
        ("/api/tasks/{task}/relations", "task_relation"),
        ("/api/tasks/{task}/attachments", "attachment"),
        ("/api/users", "user"),
        ("/api/dashboard", "task"),
    ],
)
def test_list_queries_have_an_explicit_order(client, admin, project, path, table):
    with _selects() as statements:
        response = client.get(path.format(pid=project["id"], task=project["task"]), headers=admin["headers"])
    assert response.status_code == 200, response.text
    listing = [s for s in statements if f'FROM "{table}"' in s or f"FROM {table} " in s or s.endswith(f"FROM {table}")]
    # Skip single-row lookups: .first() (LIMIT) and primary-key gets.
    listing = [s for s in listing if "LIMIT" not in s.upper() and not re.search(r'WHERE "?\w+"?\.id = ', s)]
    assert listing, statements
    assert all("ORDER BY" in s.upper() for s in listing), listing


def test_labels_are_listed_by_name(client, admin):
    pid = admin["project"]["id"]
    for name in ["zeta", "alpha", "mid"]:
        client.post(f"/api/projects/{pid}/labels", json={"name": name}, headers=admin["headers"])
    names = [label["name"] for label in client.get(f"/api/projects/{pid}/labels", headers=admin["headers"]).json()]
    assert names == ["alpha", "mid", "zeta"]


def test_users_are_listed_by_name(client):
    register(client, "Zoe", "zoe@example.com")
    session = register(client, "Adam", "adam@example.com")
    users = client.get("/api/users", headers={"Authorization": f"Bearer {session['token']}"}).json()
    assert [u["name"] for u in users] == ["Adam", "Zoe"]
