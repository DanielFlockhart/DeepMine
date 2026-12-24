"""Operator-run checks against the pinned server after EULA acceptance."""

import os
from contextlib import closing

import pytest

from deepmine.game import Action, Game
from deepmine.rules import presets

pytestmark = pytest.mark.skipif(
    os.getenv("DM_TEST_GAME") != "1", reason="Requires Java 25, game installation and accepted EULA"
)


@pytest.mark.parametrize("kit", presets(), ids=lambda s: s["name"])
def test_spawn_and_actions(kit):
    with closing(Game(kit, 314)) as game:
        for side in game.frame["players"]:
            assert side["main"]["id"] == kit["inventory"]["0"]["id"]
            for i, item in kit["inventory"].items():
                if i.isdigit():
                    assert side["inventory"][int(i)]["id"] == item["id"]
                    assert side["inventory"][int(i)]["count"] == item["count"]
        start = game.frame["players"][0]["pos"][0]
        for _ in range(5):
            game.step([Action(forward=1).checked(kit), Action().checked(kit)])
        assert game.frame["players"][0]["pos"][0] > start


def test_sword_damage():
    s = dict(presets()[0], distance=4)
    with closing(Game(s, 14)) as game:
        for _ in range(50):
            game.step([Action(forward=1, attack=True).checked(s), Action().checked(s)])
            if game.frame["damage"][0] > 0:
                break
        assert game.frame["damage"][0] > 0
        assert game.frame["damage"][1] == 0


def test_real_practice_grpc(tmp_path, monkeypatch):
    from pathlib import Path
    from tempfile import TemporaryDirectory

    import grpc
    from google.protobuf.struct_pb2 import Struct

    from deepmine.game import practice

    monkeypatch.setenv("DM_SPECTATORS", "TrustedViewer")
    with TemporaryDirectory(dir="/tmp") as folder:
        with practice(Path(folder), dict(scenarios=presets()[:1])):
            with grpc.insecure_channel("unix:" + folder + "/game.sock") as channel:
                rpc = channel.unary_unary(
                    "/deepmine.Practice/Play",
                    request_serializer=Struct.SerializeToString,
                    response_deserializer=Struct.FromString,
                )
                reset = Struct()
                reset.update(dict(reset=0, seed=7))
                first = rpc(reset, timeout=360)
                action = Struct()
                action.update(dict(actions=[dict(forward=1), {}]))
                for _ in range(5):
                    last = rpc(action, timeout=30)
                assert last["players"][0]["pos"][0] > first["players"][0]["pos"][0]
