import asyncio
import os
from unittest.mock import AsyncMock

import pytest
from fastapi import WebSocketDisconnect
from fastapi.testclient import TestClient

from deepmine import api, store
from deepmine.api import app
from deepmine.rules import Scenario, presets


def test_scenario_import_and_saved_versions(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "ROOT", tmp_path)
    kits = presets()
    crystal = next(s for s in kits if s["name"] == "Crystal")
    # Existing custom versions and in-flight cups keep their own complete loadouts.
    old = Scenario(name="Crystal", inventory={"0": {"id": "iron_sword"}}).model_dump()
    with TestClient(app, headers={"x-deepmine": "1"}) as c:
        assert c.post(
            "/api/login",
            json=dict(name="Owner", password="test-only-password", invite="secret-code"),
        ).is_success
        assert c.post("/api/scenarios", json=old).is_success
        cid = c.post("/api/cups", json=dict(name="Custom", scenarios=[old])).json()
        state = c.get("/api/state").json()
        assert state["cups"][cid]["scenarios"] == [old]
        assert state["scenarios"] == [*kits, old]
        demo = c.get("/api/tour").json()
        assert demo["scenarios"] == kits
        assert demo["cups"]["tour"]["scenarios"][0]["name"] == "Bow"
        assert c.post("/api/preview?normalize=true", json=crystal).json() == crystal
        sparse = dict(name=old["name"], inventory={"0": {"id": "iron_sword"}})
        assert c.post("/api/preview?normalize=true", json=sparse).json() == old
        assert (
            c.post("/api/preview?normalize=true", json=dict(sparse, inventory={})).status_code
            == 422
        )
        assert isinstance(c.post("/api/preview", json=crystal).json(), list)


@pytest.mark.skipif(not os.getenv("DM_STATIC"), reason="requires the bundled dashboard")
def test_bundled_dashboard():
    with TestClient(app) as c:
        page = c.get("/")
        assert page.status_code == 200 and "DeepMine" in page.text
        for asset in ("/standalone.js", "/standalone.css"):
            assert asset in page.text and c.get(asset).status_code == 200
        tour = c.get("/api/tour").json()
        rows = tour["cups"]["tour"]["standings"]
        assert [(r["rank"], r["elo"]) for r in rows] == [(1, 1526), (2, 1474)]
        assert rows[0]["eloHistory"] == [1500, 1516, 1531, 1512, 1495, 1511, 1526]
        art = c.get("/inventory.json").json()
        assert art["background"].startswith("data:image/png;base64,")
        held = art["held"]
        for item, pose in {
            "diamond_sword": "item/handheld",
            "diamond_axe": "item/handheld",
            "mace": "item/handheld_mace",
            "diamond_spear": "item/spear_in_hand",
            "bow": "item/bow",
            "crossbow": "item/crossbow",
            "trident": "item/trident_in_hand",
            "shield": "shield",
        }.items():
            assert held["hands"][item]["pose"] == pose
            assert len(held["poses"][pose]) == 2
        assert len(held["hands"]["cobblestone"]["parts"][0]["sides"]) == 6
        for model in held["hands"].values():
            assert model["pose"] in held["poses"]
            if "tile" in model:
                assert held["tiles"][model["tile"]].startswith("data:image/png;base64,")
        for scenario in tour["scenarios"]:
            for stack in scenario["inventory"].values():
                key = stack["id"]
                if stack["potion"]:
                    key += "/" + stack["potion"]
                assert art["icons"][key]["image"].startswith("data:image/png;base64,")


def test_local_live_updates():
    with TestClient(app, headers={"x-deepmine": "1"}) as c:
        credentials = dict(name="Admin", password="test-only-password", invite="secret-code")
        assert c.post("/api/login", json=credentials).is_success
        with c.websocket_connect("/api/events") as ws:
            state = ws.receive_json()
            assert state["admin"] and not state["pollSeconds"]
            with store.transaction() as data:
                data["cups"]["final"] = dict(
                    phase="Finals",
                    entries={"Admin": {"name": "Orion"}, "Rival": {"name": "Kestrel"}},
                    scenarios=[{"name": "Bow"}],
                    fixtures=[{"sides": ["Admin", "Rival"], "style": 0}],
                )
            pending = ws.receive_json()["cups"]["final"]["standings"]
            assert all(r["elo"] == 1500 and r["rank"] is None for r in pending)
            with store.transaction() as data:
                data["cups"]["final"]["fixtures"][0].update(winner=1, damage=[4, 20])
            rated = ws.receive_json()["cups"]["final"]["standings"]
            assert [(r["name"], r["elo"]) for r in rated] == [("Rival", 1516), ("Admin", 1484)]
            assert c.get("/api/state").json()["cups"]["final"]["standings"] == rated
        with store.transaction() as data:
            assert "standings" not in data["cups"]["final"]


def test_disconnect_during_a_standings_update(monkeypatch):
    ws = AsyncMock()
    ws.send_json.side_effect = WebSocketDisconnect(code=1006)
    monkeypatch.setattr(api, "view", lambda _: {"cups": {}})
    asyncio.run(api.events(ws))
    ws.send_json.assert_awaited_once()
    ws.close.assert_not_awaited()
