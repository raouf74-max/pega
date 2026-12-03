import pytest
from fastapi.testclient import TestClient

import main
from store import MemoryStore


@pytest.fixture()
def client():
    app = main.app

    async def _connect():
        main.store = MemoryStore()
        await main.store.connect()

    async def _close():
        await main.store.close()

    app.router.on_startup = [_connect]
    app.router.on_shutdown = [_close]
    with TestClient(app) as c:
        yield c


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "backend": "memory"}


def test_index_page(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "مُقصِّر" in r.text


def test_create_and_redirect(client):
    r = client.post("/api/links", json={"url": "https://pegasus.apache.org/"})
    assert r.status_code == 201
    body = r.json()
    code = body["code"]
    assert body["url"] == "https://pegasus.apache.org/"
    assert len(code) == 7

    r = client.get(f"/{code}", follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"] == "https://pegasus.apache.org/"

    r = client.get(f"/api/links/{code}")
    assert r.status_code == 200
    assert r.json()["clicks"] == 1
    assert r.json()["url"] == "https://pegasus.apache.org/"


def test_invalid_url(client):
    r = client.post("/api/links", json={"url": "not-a-url"})
    assert r.status_code == 422


def test_missing_link(client):
    assert client.get("/api/links/zzzzzzz").status_code == 404
    assert client.get("/zzzzzzz", follow_redirects=False).status_code == 404


def test_delete_link(client):
    r = client.post("/api/links", json={"url": "https://example.com/"})
    code = r.json()["code"]
    assert client.delete(f"/api/links/{code}").json() == {"deleted": True}
    assert client.get(f"/{code}", follow_redirects=False).status_code == 404
