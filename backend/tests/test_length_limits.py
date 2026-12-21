from __future__ import annotations

import pytest

from kanban_backend.models import (
    MAX_COMMENT_LENGTH,
    MAX_DESCRIPTION_LENGTH,
    MAX_NAME_LENGTH,
    MAX_TITLE_LENGTH,
)


def _task_body(admin, **overrides):
    body = {
        "projectId": admin["project"]["id"],
        "boardId": admin["board"]["id"],
        "columnId": admin["columns"][0]["id"],
        "title": "Task",
    }
    body.update(overrides)
    return body


def _assert_too_long(response, field):
    assert response.status_code == 422, response.text
    assert response.json()["message"].startswith(f"{field}: ")


def test_task_title_and_description_limits(client, admin):
    h = admin["headers"]
    assert client.post("/api/tasks", json=_task_body(admin, title="x" * MAX_TITLE_LENGTH), headers=h).status_code == 201
    _assert_too_long(client.post("/api/tasks", json=_task_body(admin, title="x" * (MAX_TITLE_LENGTH + 1)), headers=h), "title")
    _assert_too_long(
        client.post("/api/tasks", json=_task_body(admin, description="x" * (MAX_DESCRIPTION_LENGTH + 1)), headers=h),
        "description",
    )

    task = client.post("/api/tasks", json=_task_body(admin), headers=h).json()
    _assert_too_long(client.patch(f"/api/tasks/{task['id']}", json={"title": "x" * (MAX_TITLE_LENGTH + 1)}, headers=h), "title")


def test_comment_limit(client, admin):
    h = admin["headers"]
    task = client.post("/api/tasks", json=_task_body(admin), headers=h).json()
    url = f"/api/tasks/{task['id']}/comments"
    assert client.post(url, json={"body": "x" * MAX_COMMENT_LENGTH}, headers=h).status_code == 201
    _assert_too_long(client.post(url, json={"body": "x" * (MAX_COMMENT_LENGTH + 1)}, headers=h), "body")


@pytest.mark.parametrize(
    ("method", "path", "body_key"),
    [
        ("post", "/api/projects", "name"),
        ("patch", "/api/projects/{project}", "name"),
        ("post", "/api/projects/{project}/boards", "name"),
        ("post", "/api/boards/{board}/columns", "name"),
        ("patch", "/api/columns/{column}", "name"),
        ("post", "/api/projects/{project}/labels", "name"),
        ("patch", "/api/auth/me", "name"),
    ],
)
def test_name_limits(client, admin, method, path, body_key):
    url = path.format(project=admin["project"]["id"], board=admin["board"]["id"], column=admin["columns"][0]["id"])
    response = getattr(client, method)(url, json={body_key: "x" * (MAX_NAME_LENGTH + 1)}, headers=admin["headers"])
    _assert_too_long(response, body_key)


def test_register_name_limit(client):
    response = client.post(
        "/api/auth/register",
        json={"name": "x" * (MAX_NAME_LENGTH + 1), "email": "long@example.com", "password": "password123"},
    )
    _assert_too_long(response, "name")
