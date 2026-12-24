from deepmine import store, worker
from deepmine.rules import Cup, presets

from .test_deepmine import Sim


def test_unattended_run(tmp_path, monkeypatch, temp):
    monkeypatch.setattr(worker, "profile", lambda: dict(gpu=""))
    monkeypatch.setattr(worker, "GAME", tmp_path)
    (tmp_path / "eula.txt").touch()
    monkeypatch.setattr(worker, "docker", lambda *args: None)
    calls = []

    def freeze(c, name, e):
        calls.append(name)
        e.update(status="Frozen", hash="sample")
        with store.transaction() as d:
            d["cups"][c["id"]]["entries"][name] = e

    monkeypatch.setattr(worker, "train", freeze)

    class Agent:
        dead = False

        def __init__(self, *_):
            pass

        def decide(self, *_):
            return {"slot": 1}

    fight = worker.fight
    monkeypatch.setattr(worker, "fight", lambda c, i: fight(c, i, Sim, Agent))
    c = Cup(name="test", seeds=1, scenarios=presets()[:3]).model_dump()
    c.update(
        phase="Queued",
        id="cup",
        entries={
            n: dict(status="Submitted", elapsed=0, image="test", protocol="v2")
            for n in ["one", "two", "three"]
        },
    )
    (tmp_path / "cup").mkdir()
    with store.transaction() as d:
        d["cups"]["cup"] = c
    worker.run(c)
    with store.transaction() as d:
        result = d["cups"]["cup"]
        assert result["phase"] == "Finished"
        assert len(result["fixtures"]) == 18
        assert all(f["winner"] == 0 for f in result["fixtures"])
        assert calls == ["one", "two", "three"]
        assert len(list((tmp_path / "cup").glob("*.jsonl"))) == 18
