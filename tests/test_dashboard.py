import os

import pytest
from fastapi.testclient import TestClient

from deepmine.api import app


@pytest.mark.skipif(not os.getenv("DM_STATIC"), reason="requires the bundled dashboard")
def test_bundled_dashboard():
    with TestClient(app) as c:
        page = c.get("/")
        assert page.status_code == 200 and "DeepMine" in page.text
        for asset in ("/standalone.js", "/standalone.css"):
            assert asset in page.text and c.get(asset).status_code == 200
        assert c.get("/api/tour").json()["cups"]


def test_local_live_updates():
    with TestClient(app, headers={"x-deepmine": "1"}) as c:
        credentials = dict(name="Admin", password="test-only-password", invite="secret-code")
        assert c.post("/api/login", json=credentials).is_success
        with c.websocket_connect("/api/events") as ws:
            state = ws.receive_json()
            assert state["admin"] and not state["pollSeconds"]
