"""Separate breweries: nothing crosses over, and people open only the ones they belong to."""

import re
import uuid

from sqlalchemy import select

from brewing_api.application.auth import ensure_bootstrap_user
from brewing_api.application.phase3.csrf import reset_rate_limits
from brewing_api.domain.audit.models import AuditEvent
from brewing_api.domain.identity.models import Account, User
from brewing_api.main import app
from brewing_api.platform.config import get_settings
from brewing_api.platform.database import SessionLocal
from brewing_api.presentation.routes.auth import PNG
from tests.test_lab import batch_id, version_id  # noqa: F401
from tests.test_stock import _batch

API = "/api/v1"
PASSWORD = "test-password-not-a-secret"


def _add_brewery(client, name="Production", **extra):
    response = client.post(f"{API}/access/breweries", json={"name": name, **extra})
    assert response.status_code == 201, response.text
    return next(b["id"] for b in response.json()["breweries"] if b["name"] == name)


def _add_person(client, brewery_ids, username="pat", password="another-password-1"):
    response = client.post(
        f"{API}/access/accounts",
        json={"username": username, "password": password, "brewery_ids": brewery_ids},
    )
    assert response.status_code == 201, response.text
    return next(a["id"] for a in response.json()["accounts"] if a["username"] == username)


def _sign_in(client, username, password):
    return client.post(f"{API}/auth/login", json={"username": username, "password": password})


def _open(client, brewery_id):
    return client.post(f"{API}/auth/brewery", json={"brewery_id": brewery_id})


def _ids(body) -> set[str]:
    return set(re.findall(r"[0-9a-f]{8}-[0-9a-f-]{27}", str(body)))


def _routes():
    # From the published schema: app.routes holds nested routers, not the routes inside them.
    for path, item in app.openapi()["paths"].items():
        if path.startswith(API) and "/auth/" not in path and "/access" not in path:
            for method in item:
                yield method.upper(), path


def test_the_route_walk_sees_the_whole_app():
    assert len(list(_routes())) > 150


def test_every_route_keeps_breweries_apart(active_mash, monkeypatch):
    """Walks all routes, so a new one that forgets to check the owner fails here."""
    # With AI off, its routes answer 503 before they look at whose recipe or batch it is.
    monkeypatch.setattr(get_settings(), "gemini_api_key", "test-key-never-sent")
    client = active_mash["client"]
    batch, malt, *_ = _batch(client)
    client.post(f"{API}/stock/{malt['id']}", json={"mode": "add", "amount": "20000"})
    assert client.post(f"{API}/lab/batches/{batch['id']}/stock/take").status_code == 200
    client.post(
        f"{API}/lab/batches/{batch['id']}/qa-panels",
        json={"kind": "true_to_brand", "pass_percent": 75},
    )
    planned = client.post(
        f"{API}/lab/experiments",
        json={
            "control_version_id": batch["recipe_version_id"],
            "change": {"kind": "process", "text": "Closed transfer"},
            "design": "split",
        },
    )
    assert planned.status_code == 201, planned.text
    lists = [p for m, p in _routes() if m == "GET" and "{" not in p and "/metrics/" not in p]
    before = {path: client.get(path) for path in lists}
    home_ids = set().union(*(_ids(r.json()) for r in before.values() if r.status_code == 200))
    for link in (
        f"/lab/batches/{batch['id']}",
        f"/lab/experiments/{planned.json()['id']}",
        f"/brew-sessions/{active_mash['session_id']}",
    ):
        home_ids |= _ids(client.get(f"{API}{link}").json())
    # The person themselves belongs to both breweries.
    home_ids.discard(client.get(f"{API}/auth/me").json()["id"])
    assert len(home_ids) > 15

    assert _open(client, _add_brewery(client)).status_code == 200
    for path in lists:
        response = client.get(path)
        leaked = home_ids & _ids(response.text)
        assert not leaked, f"{path} shows another brewery's data"
    crossed = set()
    for method, path in _routes():
        if "{" not in path or "/ingest/" in path or "/metrics/" in path:
            continue
        for home_id in home_ids:
            reset_rate_limits()  # or "too many requests" would pass for "not found"
            url = re.sub(r"\{[^}]+\}", home_id, path)
            response = client.request(method, url, json={} if method != "GET" else None)
            empty = response.status_code == 200 and response.json() in ([], None)
            refused = 400 <= response.status_code < 500 and response.status_code != 429
            if not (empty or refused):
                crossed.add(f"{method} {path}: {response.status_code} {response.text[:200]}")
    assert not crossed, "\n".join(sorted(crossed))

    home = client.get(f"{API}/auth/me").json()["breweries"][0]["id"]
    assert _open(client, home).status_code == 200
    for path, response in before.items():
        if response.status_code == 200:
            assert _ids(client.get(path).json()) == _ids(response.json()), path


def test_each_brewery_has_its_own_name_and_is_reopened_at_sign_in(authenticated_client):
    client = authenticated_client
    client.patch(f"{API}/auth/me", json={"brewery_name": "Home"})
    production = _add_brewery(client)
    me = _open(client, production).json()
    assert (me["brewery_name"], me["brewery_id"]) == ("Production", production)
    assert [b["name"] for b in me["breweries"]] == ["Home", "Production"]
    client.post(f"{API}/auth/logout")
    assert _sign_in(client, "brewer", PASSWORD).json()["brewery_id"] == production


def test_a_page_from_another_brewery_cannot_save(authenticated_client, recipe_payload):
    client = authenticated_client
    home = client.get(f"{API}/auth/me").json()["brewery_id"]
    _open(client, _add_brewery(client))
    stale = client.post(f"{API}/recipes", json=recipe_payload, headers={"X-Brewery-Id": home})
    assert (stale.status_code, stale.json()["code"]) == (409, "BREWERY_CHANGED")
    assert client.get(f"{API}/recipes").json() == []


def test_a_person_sees_only_their_brewery_and_cannot_manage(authenticated_client):
    client = authenticated_client
    home = client.get(f"{API}/auth/me").json()["brewery_id"]
    other = _add_brewery(client, "Other Brewing", include_me=False)
    assert _open(client, other).status_code == 404
    pat = _add_person(client, [other])
    assert _sign_in(client, " PAT ", "another-password-1").status_code == 200
    me = client.get(f"{API}/auth/me").json()
    assert (me["username"], me["is_admin"], me["brewery_id"]) == ("pat", False, other)
    assert [b["id"] for b in me["breweries"]] == [other]
    assert _open(client, home).status_code == 404
    assert client.get(f"{API}/access").status_code == 403
    assert client.post(f"{API}/access/breweries", json={"name": "Mine"}).status_code == 403
    for change in ({"brewery_ids": [home]}, {"is_active": True}):
        assert client.patch(f"{API}/access/accounts/{pat}", json=change).status_code == 403


def test_only_the_admin_changes_the_brewery_name_and_logo(authenticated_client):
    client = authenticated_client
    me, logo = f"{API}/auth/me", f"{API}/auth/me/logo"
    home = client.patch(me, json={"brewery_name": "Home"}).json()["brewery_id"]
    version = client.put(logo, content=PNG + b"pixels").json()["brewery_logo_version"]
    _add_person(client, [home])
    _sign_in(client, "pat", "another-password-1")

    both = client.patch(me, json={"brewery_name": "Pat's", "display_name": "Pat"})
    assert both.status_code == 403, both.text
    assert client.put(logo, content=PNG + b"other").status_code == 403
    assert client.delete(logo).status_code == 403
    now = client.get(me).json()
    assert (now["brewery_name"], now["brewery_logo_version"]) == ("Home", version)
    assert now["display_name"] is None, "a refused save changes nothing"
    assert client.get(logo).status_code == 200, "everyone still sees the logo"
    assert client.patch(me, json={"display_name": "Pat"}).json()["display_name"] == "Pat"


def test_removing_access_ends_the_session(authenticated_client):
    client = authenticated_client
    home = client.get(f"{API}/auth/me").json()["brewery_id"]
    other = _add_brewery(client, include_me=False)
    pat = f"{API}/access/accounts/{_add_person(client, [other])}"
    admin = (client.cookies["brewing_session"], client.headers["X-CSRF-Token"])

    def as_admin(**change):
        client.cookies.clear()
        client.cookies.set("brewing_session", admin[0])
        client.headers["X-CSRF-Token"] = admin[1]
        response = client.patch(pat, json=change)
        assert response.status_code == 200, response.text
        client.cookies.clear()

    for change in (
        {"brewery_ids": [home]},
        {"new_password": "a-third-password"},
        {"is_active": False},
    ):
        password = "another-password-1" if "is_active" not in change else "a-third-password"
        client.cookies.clear()
        assert _sign_in(client, "pat", password).status_code == 200
        cookie = client.cookies["brewing_session"]
        as_admin(**change)
        client.cookies.set("brewing_session", cookie)
        assert client.get(f"{API}/auth/me").status_code == 401
    assert _sign_in(client, "pat", "a-third-password").status_code == 401


def test_owner_cannot_lock_themselves_out(authenticated_client):
    client = authenticated_client
    me = client.get(f"{API}/auth/me").json()
    mine = f"{API}/access/accounts/{me['id']}"
    other = _add_brewery(client)
    for change in ({"is_active": False}, {"brewery_ids": []}, {"brewery_ids": [other]}):
        assert client.patch(mine, json=change).status_code == 422
    assert client.patch(mine, json={"brewery_ids": [str(uuid.uuid4())]}).status_code in (404, 422)


def test_profile_name_and_sign_in_name(authenticated_client):
    client = authenticated_client
    saved = client.patch(f"{API}/auth/me", json={"display_name": " Sam "}).json()
    assert (saved["display_name"], saved["brewery_name"]) == ("Sam", None)
    change = f"{API}/auth/me/sign-in"
    wrong = client.post(change, json={"current_password": "nope", "username": "sam"})
    assert wrong.status_code == 422
    done = client.post(change, json={"current_password": PASSWORD, "username": " sam "})
    assert done.json()["username"] == "sam"
    short = client.post(change, json={"current_password": PASSWORD, "new_password": "short"})
    assert short.status_code == 422
    spaced = " keeps its spaces "
    client.post(change, json={"current_password": PASSWORD, "new_password": spaced})
    assert client.get(f"{API}/auth/me").status_code == 200, "this device stays signed in"
    assert _sign_in(client, "brewer", PASSWORD).status_code == 401
    assert _sign_in(client, "sam", spaced.strip()).status_code == 401
    assert _sign_in(client, "Sam", spaced).status_code == 200


def test_sign_in_names_are_unique_whatever_the_case(authenticated_client):
    client = authenticated_client
    home = client.get(f"{API}/auth/me").json()["brewery_id"]
    body = {"username": "BREWER", "password": "another-password-1", "brewery_ids": [home]}
    assert client.post(f"{API}/access/accounts", json=body).status_code == 409
    _add_person(client, [home])
    taken = client.post(
        f"{API}/auth/me/sign-in", json={"current_password": PASSWORD, "username": "Pat"}
    )
    assert taken.status_code == 409


def test_restart_does_not_bring_back_the_first_sign_in(authenticated_client):
    client = authenticated_client
    client.post(f"{API}/auth/me/sign-in", json={"current_password": PASSWORD, "username": "ivy"})
    with SessionLocal() as db:
        brewery = ensure_bootstrap_user(db, get_settings())
        # The handle that import_beersmith --user uses stays put.
        assert brewery.username == "brewer"
        assert db.scalars(select(Account.username)).all() == ["ivy"]
        assert len(db.scalars(select(User)).all()) == 1


def test_the_log_names_the_person(authenticated_client):
    client = authenticated_client
    me = client.get(f"{API}/auth/me").json()
    production = _add_brewery(client)
    _open(client, production)
    client.post(f"{API}/suppliers", json={"name": "Hop Shop"})
    client.post(f"{API}/inventory/locations", json={"name": "Cold room"})
    with SessionLocal() as db:
        events = db.scalars(
            select(AuditEvent).where(AuditEvent.actor_user_id == uuid.UUID(production))
        ).all()
    assert events and {str(e.account_id) for e in events} == {me["id"]}
