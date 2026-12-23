URL = "/api/v1/auth/me"


def test_brewery_name_is_saved_trimmed_and_cleared(authenticated_client):
    def save(name: str):
        return authenticated_client.patch(URL, json={"brewery_name": name})

    assert authenticated_client.get(URL).json()["brewery_name"] is None
    saved = save("  Test Kettle Works ")
    assert saved.status_code == 200, saved.text
    assert authenticated_client.get(URL).json()["brewery_name"] == "Test Kettle Works"
    assert save("   ").json()["brewery_name"] is None
    assert save("x" * 61).status_code == 422


def test_brewery_name_needs_sign_in(client):
    assert client.patch(URL, json={"brewery_name": "Nope"}).status_code in (401, 403)


def test_logo_is_saved_versioned_and_removed(authenticated_client):
    png = b"\x89PNG\r\n\x1a\n" + b"pixels"
    logo = f"{URL}/logo"
    assert authenticated_client.get(logo).status_code == 404
    first = authenticated_client.put(logo, content=png).json()["brewery_logo_version"]
    shown = authenticated_client.get(logo)
    assert (shown.content, shown.headers["content-type"]) == (png, "image/png")
    assert authenticated_client.get(URL).json()["brewery_logo_version"] == first
    changed = authenticated_client.put(logo, content=png + b"2").json()["brewery_logo_version"]
    assert changed != first
    assert authenticated_client.delete(logo).json()["brewery_logo_version"] is None
    assert authenticated_client.get(logo).status_code == 404


def test_logo_refuses_other_files_and_big_ones(authenticated_client):
    logo = f"{URL}/logo"
    svg = b"<svg onload='alert(1)'/>"
    assert authenticated_client.put(logo, content=svg).status_code == 422
    huge = b"\x89PNG\r\n\x1a\n" + b"0" * 500_000
    assert authenticated_client.put(logo, content=huge).status_code == 413


def test_logo_needs_sign_in(client):
    assert client.get(f"{URL}/logo").status_code == 401
