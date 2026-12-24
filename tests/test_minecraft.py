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
            game.step([Action(forward=1).checked(), Action().checked()])
        assert game.frame["players"][0]["pos"][0] > start


def test_sword_damage():
    s = dict(presets()[0], distance=4)
    with closing(Game(s, 14)) as game:
        for _ in range(50):
            game.step([Action(forward=1, attack=True).checked(), Action().checked()])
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
                reset.update(dict(reset=0))
                first = rpc(reset, timeout=360)
                action = Struct()
                action.update(dict(action=dict(mouseX=120, slot=2)))
                for _ in range(5):
                    last = rpc(action, timeout=30)
                assert set(first) == set(last) == {"observation", "done"}
                assert first["observation"]["hud"]["selected"] == 1
                assert last["observation"]["hud"]["selected"] == 2
                assert "P" in "".join(first["observation"]["view"])
                assert "P" not in "".join(last["observation"]["view"])


def test_spectator_listener(monkeypatch):
    """Query the real Java server during the join window, without an authenticated account."""
    import json
    import socket
    import time
    from concurrent.futures import ThreadPoolExecutor

    def read_varint(stream):
        value = 0
        for i in range(5):
            byte = stream.read(1)
            if not byte:
                raise EOFError("Server still starting")
            n = byte[0]
            value |= (n & 127) << (7 * i)
            if n < 128:
                return value
        raise AssertionError("Bad status packet")

    host = "127.0.0.1"
    with socket.socket() as sock:
        sock.bind((host, 0))
        port = sock.getsockname()[1]
    monkeypatch.setenv("DM_SPECTATORS", "TrustedViewer")
    monkeypatch.setenv("DM_SPECTATOR_PORT", str(port))
    monkeypatch.setenv("DM_JOIN_SECONDS", "5")
    scenario = presets()[0]
    with ThreadPoolExecutor(1) as pool:
        job = pool.submit(Game, scenario, 14, Game.spectators())
        try:
            # Protocol 779. The listener can open before status requests are accepted.
            handshake = b"\x00\x8b\x06\x09localhost" + port.to_bytes(2, "big") + b"\x01"
            while not job.done():
                try:
                    with (
                        socket.create_connection((host, port), timeout=2) as connection,
                        connection.makefile("rb") as stream,
                    ):
                        connection.sendall(bytes([len(handshake)]) + handshake + b"\x01\x00")
                        size = read_varint(stream)
                        assert 0 < size < 1 << 20 and read_varint(stream) == 0
                        info = json.loads(stream.read(read_varint(stream)))
                        assert info["version"]["name"] == "26.4.1"
                    break
                except (ConnectionError, TimeoutError, EOFError):
                    time.sleep(0.2)
            else:
                job.result()
                pytest.fail("No status response before match start")
            game = job.result(timeout=180)
            assert len(game.frame["players"]) == 2
            assert game.step([Action().checked()] * 2)["alive"] == [True, True]
        finally:
            job.result().close()
    with socket.socket() as sock:
        assert sock.connect_ex((host, port)) != 0


def test_check_requires_real_viewer(monkeypatch):
    monkeypatch.setenv("DM_SPECTATORS", "TestViewer")
    with pytest.raises(RuntimeError, match="No signed-in spectator joined"):
        Game(presets()[0], 14, Game.spectators(), check_seconds=2)


def test_spectator_duel_has_real_hits():
    from deepmine.protocol import player_view, spar

    scenario = dict(presets()[0], distance=8, cover=0, ticks=1200)
    with closing(Game(scenario, 14)) as game:
        hits = 0
        for _ in range(120):
            frame = game.step([spar(player_view(game.frame, i)) for i in range(2)])
            hits += sum(bool(hit["credited"] and hit["amount"] > 0) for hit in frame["hits"])
            assert all(frame["alive"])
        assert hits and all(frame["damage"])
        assert "watching" not in frame


def test_inventory_and_screen_controls():
    from deepmine.protocol import player_view

    scenario = presets()[0]
    scenario["inventory"]["9"] = dict(id="bow", count=1, enchantments={}, potion=None)
    with closing(Game(scenario, 14)) as game:

        def step(**controls):
            game.step([controls, {}])
            return player_view(game.frame, 0)

        obs = player_view(game.frame, 0)
        assert "P" in "".join(obs["view"])
        assert "bow" not in str(obs)
        assert "P" not in "".join(step(mouseX=600)["view"])
        assert "P" not in "".join(step(mouseX=600)["view"])
        assert "P" not in "".join(step(mouseX=600)["view"])
        assert "P" in "".join(step(mouseX=600)["view"])

        menu = step(inventory=True)
        assert set(menu) == {"screen", "items", "cursor", "armor", "offhand", "sounds"}
        assert menu["cursor"] == [81, 27]
        assert menu["items"][0]["icon"] == "bow"
        assert menu["items"][27]["icon"] == "diamond_sword"
        assert player_view(game.frame, 1)["screen"] == "play"
        initial = game.frame["players"][0]
        with pytest.raises(ValueError, match="Close the inventory"):
            step(attack=True)
        menu = step(mouseX=-72, mouseY=-18, slot=1)
        assert menu["cursor"] == [9, 9]
        assert menu["items"][0]["icon"] == "diamond_sword"
        assert menu["items"][27]["icon"] == "bow"
        assert step(mouseX=600, mouseY=600)["cursor"] == [161, 71]
        assert game.frame["players"][0]["yaw"] == initial["yaw"]
        assert game.frame["players"][0]["pitch"] == initial["pitch"]
        assert step(inventory=True)["hud"]["hotbar"][0]["icon"] == "bow"
        assert step(slot=2)["hud"]["selected"] == 2


@pytest.mark.parametrize("obstacle", ["wall", "invisibility", "blindness"])
def test_no_hidden_fighter(obstacle, monkeypatch):
    from deepmine import game
    from deepmine.protocol import player_view

    scenario = presets()[0]
    if obstacle == "wall":
        make = game.terrain
        monkeypatch.setattr(
            game, "terrain", lambda s, seed: make(s, seed) + [[0, 1, 0, 4, "stone"]]
        )
    else:
        scenario["effects"] = {obstacle: 0}
    with closing(Game(scenario, 14)) as duel:
        for _ in range(3):
            for i in range(2):
                assert "P" not in "".join(player_view(duel.frame, i)["view"])
            duel.step([{}, {}])
