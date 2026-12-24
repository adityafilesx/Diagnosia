"""The opt-in Studio entry points must coexist with the original application."""
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import pytest


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []
        self.tools = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "script":
            assert attributes.get("src"), "Studio scripts must be external"
        if tag == "a" and "data-stage" in attributes:
            self.tools.append(attributes["href"])
        for name in ("href", "src"):
            url = attributes.get(name)
            if url and not url.startswith(("#", "mailto:")):
                self.urls.append(url)


@pytest.mark.parametrize("entry", ["", "care.html", "login.html", "intake.html", "slot.html", "guide.html"])
def test_studio_assets_and_links(client, entry):
    path = f"/studio/{entry}"
    response = client.get(path)
    assert response.status_code == 200
    assert "script-src 'self'" in response.headers["content-security-policy"]
    assets = Assets()
    assets.feed(response.text)
    for url in set(assets.urls):
        target = urlsplit(urljoin(path, url))
        assert not target.netloc
        assert client.get(target.path).status_code == 200, url
    if entry == "":
        assert assets.tools == [
            f"care.html#/{tool}"
            for tool in ("diagnofast", "clinscribe", "lablens", "prescription", "referrals", "discharge")
        ]


def test_studio_is_opt_in(client):
    assert client.get("/").text == client.get("/index.html").text
    assert client.get("/").text != client.get("/studio/").text
    for entry in ("care.html", "login.html"):
        assert "studio.css" not in client.get(f"/{entry}").text
        assert "studio.css" in client.get(f"/studio/{entry}").text


def test_session_status_exposes_only_a_boolean(client, details):
    path = "/api/auth/session"
    guest = client.get(path)
    assert guest.status_code == 200
    assert guest.json() == {"authenticated": False}
    assert guest.headers["cache-control"] == "no-store"
    assert client.get("/api/me").status_code == 401
    assert client.post("/api/auth/register", json=details).status_code == 201
    assert client.get(path).json() == {"authenticated": True}
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get(path).json() == {"authenticated": False}
