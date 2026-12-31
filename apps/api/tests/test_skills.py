"""Skill sign-offs: who may give them, to whom, and that they stay in their brewery."""

from datetime import timedelta

import pytest

from brewing_api.domain.education.curriculum import built_in
from brewing_api.domain.education.models import SkillSignOff
from brewing_api.platform.database import SessionLocal
from brewing_api.platform.time import utc_now
from tests.test_accounts import API, PASSWORD, _add_brewery, _add_person, _open, _sign_in

URL = f"{API}/academy"
PAT = "another-password-1"
SKILLS = [s for m in built_in() for s in m.skills]


def _home(client):
    return client.get(f"{API}/auth/me").json()["brewery_id"]


def _sign(client, person, skill="do-gravity", **extra):
    body = {"account_id": person, "skill_id": skill, "shown_on": str(utc_now().date()), **extra}
    return client.post(f"{URL}/sign-offs", json=body)


def _shown(client, person=None):
    params = {"account_id": person} if person else {}
    page = client.get(f"{URL}/skills", params=params).json()
    return {s["id"]: s["sign_off"] for m in page["modules"] for s in m["skills"] if s["sign_off"]}


def _allow(client, person, **change):
    response = client.patch(f"{API}/access/accounts/{person}", json=change)
    assert response.status_code == 200, response.text


def test_every_skill_says_what_to_look_for():
    assert len({s.id for s in SKILLS}) == len(SKILLS) == 31
    assert all(3 <= len(s.look_for) <= 4 and s.title != s.id for s in SKILLS)
    # Everything but the living module on new methods has something to show.
    assert [m.id for m in built_in() if not m.skills] == ["new"]


def test_a_sign_off_reaches_the_apprentice(authenticated_client):
    client = authenticated_client
    pat = _add_person(client, [_home(client)])
    page = client.get(f"{URL}/skills", params={"account_id": pat}).json()
    assert (page["person"]["name"], page["can_sign"]) == ("pat", True)
    assert [p["name"] for p in page["people"]] == ["brewer", "pat"]
    signed = _sign(client, pat, note=" Steady hand ")
    assert signed.status_code == 201, signed.text
    assert _sign(client, pat).status_code == 409
    assert client.get(f"{URL}/team").json()[1]["skills_shown"] == 1

    _sign_in(client, "pat", PAT)
    mine = _shown(client)["do-gravity"]
    assert (mine["signed_by"], mine["note"]) == ("brewer", "Steady hand")
    assert mine["can_withdraw"] is False
    page = client.get(f"{URL}/skills").json()
    assert (page["is_me"], page["can_sign"], page["people"]) == (True, False, [])
    assert page["signers"] == ["brewer"]
    process = client.get(URL).json()["modules"][0]
    assert (process["skills_shown"], process["skills"]) == (1, 2)
    # Starting the course over is not a way to lose, or to redo, what a brewer confirmed.
    client.delete(f"{URL}/progress")
    assert list(_shown(client)) == ["do-gravity"]


def test_only_chosen_people_sign_and_never_for_themselves(authenticated_client):
    client = authenticated_client
    home = _home(client)
    admin = client.get(f"{API}/auth/me").json()["id"]
    pat = _add_person(client, [home])
    sam = _add_person(client, [home], "sam")
    assert _sign(client, admin).status_code == 403

    _sign_in(client, "pat", PAT)
    assert _sign(client, sam).status_code == 403
    assert client.get(f"{URL}/skills", params={"account_id": sam}).status_code == 403
    assert client.get(f"{URL}/skills", params={"account_id": pat}).status_code == 200

    # A reviewer the Admin chose can sign off, and still can't change anything else.
    _sign_in(client, "brewer", PASSWORD)
    _allow(client, pat, can_sign_off=True, is_reviewer=True)
    _sign_in(client, "pat", PAT)
    assert client.get(f"{API}/auth/me").json()["can_sign_off"] is True
    assert _sign(client, sam).status_code == 201
    assert _sign(client, admin).status_code == 201, "the Admin can be an apprentice too"
    assert _sign(client, pat).status_code == 403
    assert client.post(f"{API}/suppliers", json={"name": "Hop Shop"}).status_code == 403


def test_withdrawing_keeps_a_record_and_allows_a_new_sign_off(authenticated_client):
    client = authenticated_client
    home = _home(client)
    pat = _add_person(client, [home])
    sam = _add_person(client, [home], "sam")
    _allow(client, pat, can_sign_off=True)
    by_admin = _sign(client, sam).json()
    first = by_admin["modules"][0]["skills"][0]["sign_off"]["id"]

    _sign_in(client, "sam", PAT)
    assert client.delete(f"{URL}/sign-offs/{first}").status_code == 403
    _sign_in(client, "pat", PAT)
    assert client.delete(f"{URL}/sign-offs/{first}").status_code == 403, "not theirs"
    assert _sign(client, sam, "do-ph").status_code == 201
    assert client.delete(f"{URL}/sign-offs/{_shown(client, sam)['do-ph']['id']}").status_code == 204

    _sign_in(client, "brewer", PASSWORD)
    assert client.delete(f"{URL}/sign-offs/{first}").status_code == 204
    assert client.delete(f"{URL}/sign-offs/{first}").status_code == 404
    assert _shown(client, sam) == {}
    assert _sign(client, sam).status_code == 201
    with SessionLocal() as db:
        rows = db.query(SkillSignOff).filter(SkillSignOff.withdrawn_at.is_not(None)).all()
        assert {r.withdrawn_by for r in rows} == {"pat", "brewer"}


def test_sign_offs_stay_in_their_brewery(authenticated_client):
    client = authenticated_client
    home, other = _home(client), _add_brewery(client)
    pat = _add_person(client, [home, other])
    sam = _add_person(client, [home], "sam")
    signed = _sign(client, pat).json()["modules"][0]["skills"][0]["sign_off"]["id"]
    _open(client, other)
    assert _shown(client, pat) == {}
    assert client.delete(f"{URL}/sign-offs/{signed}").status_code == 404
    assert _sign(client, sam).status_code == 404
    assert client.get(f"{URL}/skills", params={"account_id": sam}).status_code == 404
    assert _sign(client, pat).status_code == 201


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ({"skill_id": "do-magic"}, 404),
        ({"shown_on": str((utc_now() + timedelta(days=3)).date())}, 422),
        ({"note": "x" * 501}, 422),
    ],
)
def test_a_sign_off_that_makes_no_sense_is_refused(authenticated_client, change, status):
    pat = _add_person(authenticated_client, [_home(authenticated_client)])
    assert _sign(authenticated_client, pat, **change).status_code == status
