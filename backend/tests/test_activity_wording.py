from __future__ import annotations

from .conftest import register


def _setup(client, admin):
    h = admin["headers"]
    pid = admin["project"]["id"]
    bob = register(client, "Bob Baker", "bob@example.com")
    client.post(f"/api/projects/{pid}/members", json={"email": "bob@example.com", "role": "member"}, headers=h)
    backend = client.post(f"/api/projects/{pid}/labels", json={"name": "backend"}, headers=h).json()
    ui = client.post(f"/api/projects/{pid}/labels", json={"name": "ui"}, headers=h).json()
    task = client.post(
        "/api/tasks",
        json={"projectId": pid, "boardId": admin["board"]["id"], "columnId": admin["columns"][0]["id"],
              "title": "Fix login", "labelIds": [ui["id"]]},
        headers=h,
    ).json()
    return task, bob["user"], backend, ui


def _latest(client, admin, task, n=1):
    activity = client.get(f"/api/tasks/{task['id']}/activity", headers=admin["headers"]).json()
    return [a["message"] for a in activity[:n]]


def _patch(client, admin, task, body):
    response = client.patch(f"/api/tasks/{task['id']}", json=body, headers=admin["headers"])
    assert response.status_code == 200, response.text


def test_assignment_names_the_assignee(client, admin):
    task, bob, _, _ = _setup(client, admin)
    _patch(client, admin, task, {"assigneeId": bob["id"]})
    assert _latest(client, admin, task) == [f"Alice Admin assigned {task['key']} to Bob Baker"]
    _patch(client, admin, task, {"assigneeId": None})
    assert _latest(client, admin, task) == [f"Alice Admin unassigned {task['key']}"]


def test_label_changes_name_each_label(client, admin):
    task, _, backend, _ = _setup(client, admin)  # the task starts with the "ui" label
    _patch(client, admin, task, {"labelIds": [backend["id"]]})
    assert sorted(_latest(client, admin, task, n=2)) == sorted(
        [
            f'Alice Admin added label "backend" to {task["key"]}',
            f'Alice Admin removed label "ui" from {task["key"]}',
        ]
    )


def test_other_changes_name_the_task(client, admin):
    task, _, _, _ = _setup(client, admin)
    key = task["key"]
    _patch(client, admin, task, {"priority": "urgent"})
    assert _latest(client, admin, task) == [f"Alice Admin changed priority of {key} from medium to urgent"]
    _patch(client, admin, task, {"title": "Fix sign-in"})
    assert _latest(client, admin, task) == [f"Alice Admin renamed {key}"]
    _patch(client, admin, task, {"dueDate": "2026-12-24"})
    assert _latest(client, admin, task) == [f"Alice Admin set the due date of {key} to 2026-12-24"]
    _patch(client, admin, task, {"dueDate": None})
    assert _latest(client, admin, task) == [f"Alice Admin removed the due date from {key}"]


def test_unchanged_fields_record_nothing(client, admin):
    task, _, _, ui = _setup(client, admin)
    before = _latest(client, admin, task, n=50)
    _patch(client, admin, task, {"labelIds": [ui["id"]], "priority": "medium"})
    assert _latest(client, admin, task, n=50) == before
