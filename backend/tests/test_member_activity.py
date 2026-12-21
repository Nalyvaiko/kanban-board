from __future__ import annotations

from .conftest import auth_header, register


def _feed(client, admin):
    activity = client.get(f"/api/projects/{admin['project']['id']}/activity", headers=admin["headers"]).json()
    return [a["message"] for a in activity]


def test_adding_changing_and_removing_a_member_is_recorded(client, admin):
    pid = admin["project"]["id"]
    bob = register(client, "Bob Baker", "bob@example.com")["user"]

    client.post(f"/api/projects/{pid}/members", json={"email": "bob@example.com", "role": "member"}, headers=admin["headers"])
    assert _feed(client, admin)[0] == "Alice Admin added Bob Baker to the project as member"

    client.patch(f"/api/projects/{pid}/members/{bob['id']}", json={"role": "admin"}, headers=admin["headers"])
    assert _feed(client, admin)[0] == "Alice Admin changed Bob Baker's role from member to admin"

    client.delete(f"/api/projects/{pid}/members/{bob['id']}", headers=admin["headers"])
    assert _feed(client, admin)[0] == "Alice Admin removed Bob Baker from the project"


def test_setting_the_same_role_records_nothing(client, admin):
    pid = admin["project"]["id"]
    bob = register(client, "Bob Baker", "bob@example.com")["user"]
    client.post(f"/api/projects/{pid}/members", json={"email": "bob@example.com", "role": "member"}, headers=admin["headers"])
    before = _feed(client, admin)
    client.patch(f"/api/projects/{pid}/members/{bob['id']}", json={"role": "member"}, headers=admin["headers"])
    assert _feed(client, admin) == before


def test_accepting_an_invitation_is_recorded(client, admin):
    dave = register(client, "Dave Diaz", "dave@example.com")
    invitation = client.post(
        f"/api/projects/{admin['project']['id']}/invitations",
        json={"email": "dave@example.com", "role": "viewer"},
        headers=admin["headers"],
    ).json()
    client.post(f"/api/invitations/{invitation['id']}/accept", headers=auth_header(dave["token"]))
    latest = client.get(f"/api/projects/{admin['project']['id']}/activity", headers=admin["headers"]).json()[0]
    assert latest["message"] == "Dave Diaz joined the project as viewer"
    assert latest["actor"]["id"] == dave["user"]["id"]


def test_a_rejected_change_records_nothing(client, admin):
    pid = admin["project"]["id"]
    before = _feed(client, admin)
    # The last admin can't be demoted.
    response = client.patch(
        f"/api/projects/{pid}/members/{admin['user']['id']}", json={"role": "member"}, headers=admin["headers"]
    )
    assert response.status_code == 400
    assert _feed(client, admin) == before
