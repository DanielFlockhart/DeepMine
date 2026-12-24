"""Opt-in live end-to-end test. Run only on a dedicated local Linux Docker worker."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from time import sleep

import pytest
from fastapi.testclient import TestClient

from deepmine import store, worker
from deepmine.api import app
from deepmine.rules import presets


@pytest.mark.skipif(
    os.getenv("DM_TEST_GAME") != "1" or not os.getenv("DM_TEST_RUNNER"),
    reason="Requires installed Minecraft, accepted EULA, Docker and tested runner image",
)
def test_live_cup(monkeypatch):
    monkeypatch.setenv("DM_AGENT_IMAGE", os.environ["DM_TEST_RUNNER"])
    clients = [TestClient(app, headers={"x-deepmine": "1"}) for _ in range(2)]
    admin, guest = clients
    for client, name in zip(clients, ["Left", "Right"]):
        invite = "secret-code" if client is admin else admin.post("/api/invite").json()
        client.post(
            "/api/login", json=dict(name=name, password="local-tournament", invite=invite)
        ).raise_for_status()
    scenario = dict(presets()[0], distance=6, ticks=60, cover=0)
    cid = (
        admin.post(
            "/api/cups",
            json=dict(name="Rehearsal", seconds=180, seeds=1, deadline=250, scenarios=[scenario]),
        )
        .raise_for_status()
        .json()
    )
    url = "/api/cups/" + cid
    starter = admin.get("/api/starter.zip").raise_for_status().content
    for client in clients:
        client.post(url + "/upload?agent=Starter&version=1", content=starter).raise_for_status()
    admin.post(url + "/start").raise_for_status()
    with store.transaction() as d:
        cup = d["cups"][cid]
    live = set()
    with ThreadPoolExecutor(1) as pool:
        job = pool.submit(worker.run, cup)
        previous = None
        while not job.done():
            data = guest.get("/api/state").raise_for_status().json()["cups"][cid]
            marker = (
                data["phase"],
                data.get("live"),
                [e["status"] for e in data["entries"].values()],
            )
            if previous != marker:
                print("Worker", marker, flush=True)
                previous = marker
            index = data.get("live")
            if index is not None and index not in live:
                frames = guest.get(f"{url}/replay/{index}")
                if frames.is_success and frames.json()["frames"] and not frames.json()["done"]:
                    live.add(index)
            sleep(0.25)
        job.result()
    with store.transaction() as d:
        result = d["cups"][cid]
    assert result["phase"] == "Finished"
    for name, entry in result["entries"].items():
        print(name, entry["status"], entry["elapsed"], len(entry["metrics"]), entry["hash"])
        assert entry["protocol"] == result["profile"]["protocol"] == "v2"
        assert entry["status"] == "Frozen" and entry["metrics"] and entry["elapsed"] <= 180
        assert worker.checkpoint(store.ROOT / cid / name / "model") == entry["hash"]
    first, second = result["fixtures"]
    assert first["sides"] == second["sides"][::-1]
    for i, f in enumerate([first, second]):
        frames = [
            json.loads(line)
            for line in guest.get(f"{url}/replay/{i}?offset=-1")
            .raise_for_status()
            .content.splitlines()
        ]
        print("Final", i, f, len(frames), "frames", flush=True)
        assert f["reason"] != "Forfeit" and sum(f["damage"]) > 0
        assert frames[-1]["tick"] == f["ticks"] and len(frames) == f["ticks"] + 1
        assert any(frame.get("hits") for frame in frames)
        assert all("observations" not in frame for frame in frames)
        for frame in frames[1:]:
            for action in frame["actions"]:
                assert not {"tick", "yaw", "pitch", "move", "glide"} & action.keys()
                assert {"mouseX", "mouseY", "inventory"} <= action.keys()
    scores = admin.get("/api/state").json()["cups"][cid]["standings"]
    print("Standings", scores, flush=True)
    assert len(scores) == 2 and live == {0, 1}
