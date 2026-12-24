"""Integration tests restricted to a local Firestore emulator."""

import os
import secrets

import pytest
from fastapi.testclient import TestClient

from deepmine import store
from deepmine.api import app


@pytest.fixture(autouse=True)
def emulator(monkeypatch):
    host = os.environ.get("FIRESTORE_EMULATOR_HOST", "")
    assert host.startswith(("127.0.0.1:", "localhost:")), "Local Firestore emulator required"
    monkeypatch.setattr(store, "FIRESTORE_PROJECT", "demo-deepmine-" + secrets.token_hex(4))
    monkeypatch.setenv("DM_ADMIN_CODE", "test-only-bootstrap")
    monkeypatch.setenv("DM_HTTPS", "1")


def test_signup_and_restart():
    def client():
        return TestClient(app, base_url="https://testserver", headers={"x-deepmine": "1"})

    doc = store.firestore_client(store.FIRESTORE_PROJECT).document("deepmine/console")
    credentials = dict(name="Admin", password="test-only-password")
    with client() as c:
        assert c.get("/api/state").status_code == 401
        assert c.post("/api/login", json=credentials).status_code == 403
        assert not doc.get().exists
        r = c.post("/api/login", json=dict(credentials, invite="test-only-bootstrap"))
        assert r.is_success and "secure" in r.headers["set-cookie"].lower()
        assert "__session" in c.cookies and "dm" not in c.cookies
        before = doc.get().update_time
        assert c.get("/api/state").json()["pollSeconds"] == 30
        assert doc.get().update_time == before
        invite = c.post("/api/invite").json()
    store.firestore_client.cache_clear()
    with client() as c:
        assert c.post("/api/login", json=credentials).is_success
        assert c.get("/api/state").json()["admin"]
        assert c.post("/api/logout").is_success
        assert "__session" not in c.cookies
        assert c.get("/api/state").status_code == 401
        guest = dict(credentials, name="Guest", invite=invite)
        assert c.post("/api/login", json=guest).is_success
        assert not c.get("/api/state").json()["admin"]
        assert c.post("/api/login", json=dict(guest, name="Other")).status_code == 403


def test_competing_writes():
    for i in range(2):
        with pytest.raises(store.StateConflict):
            with store.transaction() as stale:
                stale["invites"].append("stale")
                with store.transaction() as fresh:
                    fresh["invites"].append(str(i))
    with store.transaction() as data:
        assert data["invites"] == ["0", "1"]


def test_oversized_write_leaves_data_intact():
    with pytest.raises(store.StateFull):
        with store.transaction() as data:
            data["invites"].append(secrets.token_hex(1_000_000))
    with store.transaction() as data:
        assert data == store.empty_state()
