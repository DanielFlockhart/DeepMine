import tempfile
from pathlib import Path

import pytest

from deepmine import game
from deepmine.rules import presets


def test_training_rpc(monkeypatch):
    grpc = pytest.importorskip("grpc")
    from google.protobuf.struct_pb2 import Struct

    class MockGame:
        def __init__(self, s, seed):
            self.scenario = s
            self.frame = {"observations": [{}, {}], "damage": [0, 0], "seed": seed}

        def step(self, pair):
            self.frame["yaw"] = pair[0]["yaw"]

        def close(self):
            pass

    monkeypatch.setattr(game, "Game", MockGame)
    with tempfile.TemporaryDirectory(dir="/tmp") as folder:
        with game.practice(Path(folder), dict(scenarios=presets())):
            with grpc.insecure_channel("unix:" + folder + "/game.sock") as channel:
                call = channel.unary_unary(
                    "/deepmine.Practice/Play",
                    request_serializer=Struct.SerializeToString,
                    response_deserializer=Struct.FromString,
                )
                start = Struct()
                start.update({"reset": 0, "seed": 3})
                assert call(start, timeout=3)["seed"] == 3
                request = Struct()
                request.update({"actions": [{"yaw": 30}, {}]})
                assert call(request, timeout=3)["yaw"] == 30
