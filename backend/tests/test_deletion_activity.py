from __future__ import annotations

from .conftest import auth_header, register


def _task(client, admin, title="Doomed"):
    return client.post(
        "/api/tasks",
        json={
            "projectId": admin["project"]["id"],
            "boardId": admin["board"]["id"],
            "columnId": admin["columns"][0]["id"],
            "title": title,
        },
        headers=admin["headers"],
    ).json()


def _project_feed(client, admin):
    return client.get(f"/api/projects/{admin['project']['id']}/activity", headers=admin["headers"]).json()


def test_deleting_a_task_is_recorded_on_the_project_feed(client, admin):
    task = _task(client, admin)
    assert client.delete(f"/api/tasks/{task['id']}", headers=admin["headers"]).status_code == 204

    feed = _project_feed(client, admin)
    latest = feed[0]
    assert latest["message"] == f"Alice Admin deleted {task['key']}"
    assert latest["taskId"] is None
    assert latest["actor"]["id"] == admin["user"]["id"]
    # The task's own history is gone with it, as before.
    assert not any(a["taskId"] == task["id"] for a in feed)


def test_removing_an_attachment_is_recorded(client, admin):
    task = _task(client, admin)
    uploaded = client.post(
        f"/api/tasks/{task['id']}/attachments",
        files={"file": ("spec.pdf", b"%PDF", "application/pdf")},
        headers=admin["headers"],
    ).json()
    assert client.delete(f"/api/attachments/{uploaded['id']}", headers=admin["headers"]).status_code == 204

    messages = [a["message"] for a in client.get(f"/api/tasks/{task['id']}/activity", headers=admin["headers"]).json()]
    assert messages[0] == f"Alice Admin removed spec.pdf from {task['key']}"
    assert f"Alice Admin attached spec.pdf to {task['key']}" in messages


def test_a_rejected_delete_records_nothing(client, admin):
    task = _task(client, admin)
    before = len(_project_feed(client, admin))
    outsider = register(client, "Mallory", "mallory@example.com")
    assert client.delete(f"/api/tasks/{task['id']}", headers=auth_header(outsider["token"])).status_code == 403
    assert len(_project_feed(client, admin)) == before
