import json

import pytest
from fastapi.testclient import TestClient

from deepmine import store, worker
from deepmine.api import app
from deepmine.game import Action, commands, terrain
from deepmine.rules import Cup, Scenario, digest, lock, outcome, presets, standings

from .screens import play_view


def test_private_competition():
    a, b = [TestClient(app, headers={"x-deepmine": "1"}) for _ in range(2)]

    def login(who, name, invite):
        return who.post(
            "/api/login", json=dict(name=name, password="example-strong-password", invite=invite)
        )

    assert a.get("/api/state").status_code == 401
    assert login(a, "Alice", "secret-code").status_code == 200
    invite = a.post("/api/invite").json()
    assert login(b, "Bob", invite).status_code == 200
    assert login(b, "Carol", invite).status_code == 403
    assert b.post("/api/invite").status_code == 403
    config = dict(name="Cup", scenarios=presets()[:1], seeds=1)
    cid = a.post("/api/cups", json=config).json()
    endpoint = f"/api/cups/{cid}"
    entry = dict(
        name="Agent",
        version="1",
        image="sha256:" + "f" * 64,
        training=["private"],
        inference=["serve"],
    )
    assert a.post(endpoint + "/entry", json=dict(entry, protocol="v1")).status_code == 422
    assert a.post(endpoint + "/entry", json=entry).status_code == 200
    assert "private" not in b.get("/api/state").text
    assert a.post(endpoint + "/start").status_code == 409
    assert b.post(endpoint + "/entry", json=entry).status_code == 200
    with store.transaction() as d:
        assert d["cups"][cid]["entries"]["Bob"]["protocol"] == "v2"
        d["cups"][cid]["entries"]["Bob"]["protocol"] = "v1"
    stale = a.post(endpoint + "/start")
    assert stale.status_code == 409 and "resubmit" in stale.text
    with store.transaction() as d:
        stale_cup = d["cups"][cid]
        assert stale_cup["phase"] == "Open"
        with pytest.raises(RuntimeError, match="protocol v2"):
            worker.run(stale_cup)
    assert b.post(endpoint + "/entry", json=dict(entry, protocol="v2")).is_success
    assert a.post(endpoint + "/start").status_code == 200
    assert b.post(endpoint + "/entry", json=entry).status_code == 409
    with store.transaction() as d:
        c = d["cups"][cid]
        c["phase"] = "Open"
        lock(c, {})
    assert "secret" not in a.get("/api/state").json()["cups"][cid]
    assert a.post("/api/logout").is_success
    assert a.get("/api/state").status_code == 401


def contest():
    c = Cup(name="Test", scenarios=presets()[:2], seeds=2, misses=2).model_dump()
    c.update(phase="Open", entries=dict(a={}, b={}, c={}), id="cup")
    lock(c, {})
    return c


def test_scheduling():
    c = contest()
    assert digest(c["secret"]) == c["commitment"]
    assert len(c["fixtures"]) == 24
    for f in c["fixtures"]:
        assert dict(f, sides=f["sides"][::-1]) in c["fixtures"]
    with pytest.raises(ValueError):
        lock(c, {})


def test_points():
    c = contest()
    c["fixtures"] = [dict(sides=["a", "b"], damage=[4, 2], winner=0, style=0)] * 5 + [
        dict(sides=["b", "a"], damage=[5, 5], winner=None, style=1)
    ]
    assert standings(c)[0]["score"] == 75
    assert outcome([True, True], [1, 2]) == (1, "Damage")
    assert outcome([False, True], [19, 1])[0] == 1
    assert outcome([False, False], [1, 2])[0] is None
    assert outcome([True, True], [5, 5])[0] is None


def test_presets():
    assert len(presets()) == 23
    for s in presets():
        assert terrain(s, 123) == terrain(s, 123)
        assert any("item replace" in cmd for cmd in commands(s))
    with pytest.raises(ValueError):
        Scenario(**dict(s, size=25))
    with pytest.raises(ValueError):
        Action(yaw=200)
    with pytest.raises(ValueError):
        Action(teleport=True)
    with pytest.raises(ValueError):
        Action(use=True, attack=True).checked()


def test_checkpoint(tmp_path):
    path = tmp_path / "model"
    path.write_bytes(b"abc")
    assert worker.checkpoint(path).startswith("ba7816")
    link = tmp_path / "link"
    link.symlink_to(path)
    with pytest.raises(RuntimeError):
        worker.checkpoint(link)


class Sim:
    def __init__(self, s, seed):
        self.blocks = []
        self.frame = dict(
            observations=[play_view(), play_view(17)], alive=[True, True], damage=[0, 0]
        )

    def step(self, actions):
        self.frame["damage"][0] += 1
        if self.frame["damage"][0] == 4:
            self.frame["alive"][1] = False

    def close(self):
        pass


@pytest.mark.parametrize("late", [True, False])
def test_match(tmp_path, late):
    calls = []

    class Bot:
        dead = False

        def __init__(self, c, name, stack):
            self.name = name

        def decide(self, obs, budget):
            assert set(obs) == {"screen", "hud", "view", "sounds"}
            calls.append((self.name, obs["hud"]["health"]))
            return None if late else {"forward": 1}

    c = contest()
    (tmp_path / "cup").mkdir()
    worker.fight(c, 0, Sim, Bot)
    f = c["fixtures"][0]
    a, b = f["sides"]
    assert calls[:4] == [(a, 20), (b, 17), (b, 17), (a, 20)]
    assert f["reason"] == ("Forfeit" if late else "Elimination")
    frames = [json.loads(line) for line in (tmp_path / "cup/0.jsonl").read_text().splitlines()]
    assert len(frames) == (2 if late else 5)
    assert "observations" not in frames[0]


def test_demo():
    client = TestClient(app)
    assert client.get("/api/tour").json()["tour"]
    assert len(client.get("/api/tour/1").json()["frames"]) == 201


def test_preview():
    res = TestClient(app, headers={"x-deepmine": "1"}).post("/api/preview", json=presets()[0])
    assert res.status_code == 200 and len(res.json()) > 100
