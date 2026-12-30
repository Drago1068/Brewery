"""Reviewers look and comment, and can't change anything else; sign-in is safe on the internet."""

from brewing_api.application.auth import MAX_WRONG_PASSWORDS
from brewing_api.application.phase3.csrf import reset_rate_limits
from brewing_api.main import app
from brewing_api.platform.config import get_settings
from brewing_api.presentation.dependencies import REVIEWER_SAVES
from brewing_api.presentation.routes.auth import PNG
from tests.test_accounts import API, PASSWORD, _add_brewery, _sign_in

PAT = "another-password-1"
WEB = "https://brewery.example.ts.net"
COMMENT = {"page": "/recipes/abc-1", "page_title": "House IPA", "body": "Too much Citra late?"}


def _add_reviewer(client, brewery_ids=None):
    home = client.get(f"{API}/auth/me").json()["brewery_id"]
    body = {
        "username": "pat",
        "display_name": "Pat",
        "password": PAT,
        "is_reviewer": True,
        "brewery_ids": brewery_ids or [home],
    }
    response = client.post(f"{API}/access/accounts", json=body)
    assert response.status_code == 201, response.text
    return next(a["id"] for a in response.json()["accounts"] if a["username"] == "pat")


def test_a_reviewer_reads_but_every_other_save_is_refused(authenticated_client, recipe_payload):
    client = authenticated_client
    version = client.post(f"{API}/recipes", json=recipe_payload).json()["version_id"]
    _add_reviewer(client)
    assert _sign_in(client, "pat", PAT).status_code == 200
    assert client.get(f"{API}/auth/me").json()["is_reviewer"] is True
    assert client.get(f"{API}/recipes").json()[0]["version_id"] == version
    assert client.delete(f"{API}/academy/progress").status_code == 204

    checked = 0
    for path, item in app.openapi()["paths"].items():
        for method in {m.upper() for m in item} - {"GET"}:
            skip = path.endswith("/auth/login") or "/ingest/" in path
            if skip or (method, path) in REVIEWER_SAVES:
                continue
            reset_rate_limits()
            url = path
            while "{" in url:
                url = url[: url.index("{")] + version + url[url.index("}") + 1 :]
            # The logo is raw bytes, checked before the route is reached.
            body = {"content": PNG} if path.endswith("/me/logo") else {"json": {}}
            response = client.request(method, url, **body)
            assert response.status_code == 403, f"{method} {path}: {response.text}"
            assert response.json()["code"] == "REVIEW_ONLY", path
            checked += 1
    assert checked > 100
    known = {(m.upper(), p) for p, item in app.openapi()["paths"].items() for m in item}
    assert known >= REVIEWER_SAVES, "a listed route no longer exists"


def test_comments_from_a_reviewer_reach_the_brewer(authenticated_client):
    client = authenticated_client
    url = f"{API}/comments"
    own = client.post(url, json={**COMMENT, "page": "/", "body": "Mine"}).json()
    _add_reviewer(client)
    _sign_in(client, "pat", PAT)
    added = client.post(url, json=COMMENT)
    assert added.status_code == 201, added.text
    assert (added.json()["author"], added.json()["done"]) == ("Pat", False)
    second = client.post(url, json={**COMMENT, "body": "Oops"}).json()
    assert client.delete(f"{url}/{second['id']}").status_code == 204
    assert client.delete(f"{url}/{own['id']}").status_code == 403
    one = f"{url}/{added.json()['id']}"
    assert client.patch(one, json={"done": True}).status_code == 403

    _sign_in(client, "brewer", PASSWORD)
    assert [c["body"] for c in client.get(url).json()] == [COMMENT["body"], "Mine"]
    here = client.get(url, params={"page": COMMENT["page"]}).json()
    assert [c["body"] for c in here] == [COMMENT["body"]]
    assert client.patch(one, json={"done": True}).json()["done"] is True
    assert client.patch(one, json={"done": False}).json()["done"] is False
    assert client.delete(one).status_code == 204


def test_comments_stay_in_their_brewery_and_link_only_inside_the_app(authenticated_client):
    client = authenticated_client
    url = f"{API}/comments"
    mine = client.post(url, json=COMMENT).json()
    for page in ("https://evil.example", "//evil.example", "javascript:alert(1)", "/a?b=c", ""):
        assert client.post(url, json={**COMMENT, "page": page}).status_code == 422, page
    assert client.post(url, json={**COMMENT, "body": "  "}).status_code == 422
    client.post(f"{API}/auth/brewery", json={"brewery_id": _add_brewery(client)})
    assert client.get(url).json() == []
    assert client.delete(f"{url}/{mine['id']}").status_code == 404
    assert client.patch(f"{url}/{mine['id']}", json={"done": True}).status_code == 404


def test_reviewing_can_be_turned_off_but_not_on_for_the_owner(authenticated_client):
    client = authenticated_client
    me = client.get(f"{API}/auth/me").json()["id"]
    pat = _add_reviewer(client)
    owner = client.patch(f"{API}/access/accounts/{me}", json={"is_reviewer": True})
    assert owner.status_code == 422
    client.patch(f"{API}/access/accounts/{pat}", json={"is_reviewer": False})
    _sign_in(client, "pat", PAT)
    assert client.post(f"{API}/suppliers", json={"name": "Hop Shop"}).status_code == 201


def test_wrong_passwords_run_out_per_address(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "cors_origins", ["http://testserver", WEB])

    def outside(username, password):
        return client.post(
            f"{API}/auth/login",
            json={"username": username, "password": password},
            headers={"Origin": WEB},
        )

    for _ in range(MAX_WRONG_PASSWORDS):
        assert outside("Brewer", "wrong").status_code == 401
    locked = outside("brewer", PASSWORD)
    assert (locked.status_code, locked.json()["code"]) == (429, "TOO_MANY_SIGN_INS")
    assert int(locked.headers["Retry-After"]) > 0
    assert _sign_in(client, "brewer", PASSWORD).status_code == 200, "home stays open"


def test_the_cookie_is_https_only_on_the_web_address(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "cors_origins", ["http://testserver", WEB])
    body = {"username": "brewer", "password": PASSWORD}
    web = client.post(f"{API}/auth/login", json=body, headers={"Origin": WEB})
    home = client.post(f"{API}/auth/login", json=body)
    assert "Secure" in web.headers["set-cookie"] and "HttpOnly" in web.headers["set-cookie"]
    assert "Secure" not in home.headers["set-cookie"]
    other = {"Origin": "https://evil.example"}
    assert client.post(f"{API}/auth/login", json=body, headers=other).status_code == 403
