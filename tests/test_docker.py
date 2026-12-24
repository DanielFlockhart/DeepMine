"""Opt-in integration test on a dedicated host with a locally built image."""

import contextlib
import os

import pytest

from deepmine import store, worker
from deepmine.rules import presets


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
        for t in range(3):
            result = agent.decide(dict(tick=t, self={}, visible=[]), 0.25, cup["scenarios"][0])
            assert result and result["yaw"] == 15
