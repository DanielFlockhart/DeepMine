"""Opt-in integration test on a dedicated host with a locally built image."""

import contextlib
import os

import pytest

from deepmine import store, worker
from deepmine.rules import presets

from .screens import play_view


@pytest.mark.skipif(
    not os.getenv("DM_TEST_IMAGE"), reason="Set DM_TEST_IMAGE to an example image digest"
)
def test_docker(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "ROOT", tmp_path)
    monkeypatch.setattr(store, "ROOT", tmp_path)
    monkeypatch.setattr(store, "URL", None)
    monkeypatch.setattr(worker, "practice", lambda *_: contextlib.nullcontext())
    entry = dict(
        name="agent",
        training=["python", "train.py"],
        inference=["python", "compete.py"],
        elapsed=0,
        logs=[],
        metrics=[],
        image=os.environ["DM_TEST_IMAGE"],
    )
    cup = dict(
        id="test",
        entries=dict(a=entry),
        profile=dict(gpu="", cpu="0", ram="512m"),
        seconds=10,
        scenarios=presets()[:1],
    )
    with store.transaction() as d:
        d["cups"]["test"] = cup
    worker.train(cup, "a", entry)
    assert entry["metrics"] and entry["status"] == "Frozen"
    with contextlib.ExitStack() as stack:
        agent = worker.Agent(cup, "a", stack)
        for _ in range(3):
            result = agent.decide(play_view(), 0.25)
            assert result and abs(result["mouseX"]) == 80


@pytest.mark.skipif(not os.getenv("DM_TEST_RUNNER"), reason="Requires a local runner image")
def test_uploaded_agent(tmp_path):
    import io
    import zipfile

    from deepmine.artifacts import save_source

    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        z.writestr(
            "train.py",
            """from pathlib import Path
import time
assert Path('/practice/game.sock').is_socket()
assert Path('/practice/scenarios.json').read_text() == '["Sword"]'
Path('/output/model').write_text('42')
print('DM_METRIC {"gain": 0.4}', flush=True)
time.sleep(20)
""",
        )
        z.writestr(
            "compete.py",
            """from pathlib import Path
import json,sys
assert not Path('/practice/game.sock').exists()
assert not Path('/var/run/docker.sock').exists()
print("READY",flush=True)
for index, line in enumerate(sys.stdin):
    assert set(json.loads(line)) == {'screen','hud','view','sounds'}
    responses = [dict(tick=1, yaw=0), dict(move=[9, 0]), dict(forward=0.25),
                 dict(mouseX=int(Path('/model').read_text()))]
    print(json.dumps(responses[index]),flush=True)
""",
        )
    e = dict(
        archive=save_source(stream.getvalue()),
        image=os.environ["DM_TEST_RUNNER"],
        training=["python", "-u", "train.py"],
        inference=["python", "-u", "compete.py"],
        elapsed=0,
        logs=[],
        metrics=[],
    )
    cup = dict(
        id="verify",
        entries={"player": e},
        profile=dict(gpu="", cpu="0", ram="512m"),
        seconds=4,
        scenarios=presets()[:1],
    )
    with store.transaction() as d:
        d["cups"]["verify"] = cup
    worker.train(cup, "player", e)
    assert e["elapsed"] == 4 and e["metrics"][0]["gain"] == 0.4 and e["status"] == "Frozen"
    with contextlib.ExitStack() as stack:
        bot = worker.Agent(cup, "player", stack)
        for _ in range(3):
            assert bot.decide(play_view(), 0.5) is None
        assert bot.decide(play_view(), 0.5)["mouseX"] == 42
