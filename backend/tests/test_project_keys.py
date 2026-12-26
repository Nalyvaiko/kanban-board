from __future__ import annotations

import pytest


def _create(client, admin, **body):
    return client.post("/api/projects", json={"name": "Demo", **body}, headers=admin["headers"])


def test_auto_key_gets_a_number_instead_of_a_conflict(client, admin):
    # The admin fixture already owns a project keyed DEMO.
    second = _create(client, admin)
    assert second.status_code == 201, second.text
    assert second.json()["key"] == "DEMO2"
    assert _create(client, admin).json()["key"] == "DEMO3"


def test_auto_key_suffix_stays_within_the_length_limit(client, admin):
    long_name = "Supercalifragilistic"
    keys = [_create(client, admin, name=long_name).json()["key"] for _ in range(3)]
    assert keys == ["SUPERC", "SUPERC2", "SUPERC3"]
    assert all(len(k) <= 10 for k in keys)


def test_explicit_key_that_is_taken_is_still_a_conflict(client, admin):
    assert _create(client, admin, key="demo").status_code == 409


@pytest.mark.parametrize(("sent", "stored"), [("web", "WEB"), ("w-e b", "WEB"), ("ABCDEFGHIJ", "ABCDEFGHIJ")])
def test_explicit_key_is_cleaned(client, admin, sent, stored):
    response = _create(client, admin, key=sent)
    assert response.status_code == 201, response.text
    assert response.json()["key"] == stored


@pytest.mark.parametrize("bad", ["ABCDEFGHIJK", "!!!", "--"])
def test_explicit_key_must_be_1_to_10_letters_or_digits(client, admin, bad):
    assert _create(client, admin, key=bad).status_code == 400


@pytest.mark.parametrize("blank", [None, "", "   "])
def test_blank_key_means_auto(client, admin, blank):
    response = _create(client, admin, name="Mobile App", key=blank)
    assert response.status_code == 201
    assert response.json()["key"] == "MOBILE"


def test_task_keys_use_the_suffixed_project_key(client, admin):
    project = _create(client, admin).json()
    board = client.get(f"/api/projects/{project['id']}/boards", headers=admin["headers"]).json()[0]
    column = client.get(f"/api/boards/{board['id']}/data", headers=admin["headers"]).json()["columns"][0]
    task = client.post(
        "/api/tasks",
        json={"projectId": project["id"], "boardId": board["id"], "columnId": column["id"], "title": "T"},
        headers=admin["headers"],
    ).json()
    assert task["key"] == "DEMO2-1"
