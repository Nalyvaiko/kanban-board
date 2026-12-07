from __future__ import annotations

import pytest


def _create_label(client, admin, name):
    response = client.post(
        f"/api/projects/{admin['project']['id']}/labels",
        json={"name": name},
        headers=admin["headers"],
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.parametrize(("sent", "stored"), [("#3B82F6", "#3b82f6"), (" #abc ", "#abc")])
def test_label_color_accepts_hex(client, admin, sent, stored):
    response = client.post(
        f"/api/projects/{admin['project']['id']}/labels",
        json={"name": "ui", "color": sent},
        headers=admin["headers"],
    )
    assert response.status_code == 201, response.text
    assert response.json()["color"] == stored


@pytest.mark.parametrize("bad", ["red", "#12345", "#gggggg", "url(https://evil.example/x)", "#3b82f6; x"])
def test_label_color_rejects_anything_else(client, admin, bad):
    response = client.post(
        f"/api/projects/{admin['project']['id']}/labels",
        json={"name": "ui", "color": bad},
        headers=admin["headers"],
    )
    assert response.status_code == 400
    assert client.get(f"/api/projects/{admin['project']['id']}/labels", headers=admin["headers"]).json() == []


def test_label_color_defaults_to_the_palette(client, admin):
    label = _create_label(client, admin, "frontend")
    assert label["color"].startswith("#")


def test_rename_label_rejects_blank_name(client, admin):
    label = _create_label(client, admin, "frontend")
    response = client.patch(
        f"/api/labels/{label['id']}", json={"name": "   "}, headers=admin["headers"]
    )
    assert response.status_code == 400


def test_rename_label_rejects_duplicate_name(client, admin):
    _create_label(client, admin, "frontend")
    backend = _create_label(client, admin, "backend")
    response = client.patch(
        f"/api/labels/{backend['id']}", json={"name": " Frontend "}, headers=admin["headers"]
    )
    assert response.status_code == 409


def test_rename_label_to_its_own_name_is_allowed(client, admin):
    label = _create_label(client, admin, "frontend")
    response = client.patch(
        f"/api/labels/{label['id']}", json={"name": "FRONTEND"}, headers=admin["headers"]
    )
    assert response.status_code == 200
    assert response.json()["name"] == "frontend"
