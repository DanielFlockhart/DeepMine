import tempfile
from pathlib import Path

import pytest

from deepmine import game
from deepmine.rules import presets

from .screens import play_view


def test_training_rpc(monkeypatch):
    grpc = pytest.importorskip("grpc")
    from google.protobuf.json_format import MessageToDict
    from google.protobuf.struct_pb2 import Struct

    moves = []
    fail = False

    class MockGame:
        def __init__(self, s, seed):
            if fail:
                raise RuntimeError("Private telemetry must stay on the server")
            self.scenario = s
            self.frame = {
                "observations": [play_view(), play_view(11)],
                "players": [{"secret": 4}, {"secret": 9}],
                "hits": [],
                "damage": [7, 2],
                "alive": [True, True],
                "seed": seed,
            }

        def step(self, pair):
            moves.append(pair)
            self.frame["alive"][1] = False

        def close(self):
            pass

    monkeypatch.setattr(game, "Game", MockGame)
    with tempfile.TemporaryDirectory(dir="/tmp") as folder:
        with game.practice(Path(folder), dict(scenarios=presets())):
            with grpc.insecure_channel("unix:" + folder + "/game.sock") as channel:
                rpc = channel.unary_unary(
                    "/deepmine.Practice/Play",
                    request_serializer=Struct.SerializeToString,
                    response_deserializer=Struct.FromString,
                )

                def call(**data):
                    req = Struct()
                    req.update(data)
                    return MessageToDict(rpc(req, timeout=3))

                def reject(code, **data):
                    with pytest.raises(grpc.RpcError) as err:
                        call(**data)
                    assert err.value.code() == code

                reject(grpc.StatusCode.FAILED_PRECONDITION, action={})
                for request in [
                    dict(reset=0, seed=3),
                    dict(reset=True),
                    dict(reset=1.5),
                    dict(reset=-1),
                    dict(reset=0, action={}),
                    dict(reset=0, side=1),
                ]:
                    reject(grpc.StatusCode.INVALID_ARGUMENT, **request)
                assert call(reset=0) == {"observation": play_view(), "done": False}
                for request in [
                    dict(actions=[{}, {}]),
                    dict(action=[], side=1),
                    dict(action={"yaw": 30}),
                    dict(action={"move": [9, 0]}),
                    dict(action={"forward": 0.1}),
                    dict(action={"attack": 1}),
                    dict(action={"slot": 0}),
                ]:
                    reject(grpc.StatusCode.INVALID_ARGUMENT, **request)
                assert not moves
                assert call(action={"mouseX": 30, "jump": True}) == {
                    "observation": play_view(),
                    "done": True,
                    "result": "win",
                }
                assert moves[0][0]["mouseX"] == 30 and moves[0][0]["jump"]
                assert moves[0][1]["mouseX"] == 80
                reject(grpc.StatusCode.FAILED_PRECONDITION, action={})
                assert call(reset=0)["done"] is False
                fail = True
                with pytest.raises(grpc.RpcError) as failure:
                    call(reset=0)
                assert failure.value.code() == grpc.StatusCode.INTERNAL
                assert failure.value.details() == "Practice unavailable"
