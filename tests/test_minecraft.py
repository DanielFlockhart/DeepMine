"""Operator-run checks against the pinned server after EULA acceptance."""

import io
import json
import math
import os
import re
from contextlib import closing
from zipfile import ZipFile

import pytest

from deepmine.game import GAME, Action, Game
from deepmine.rules import presets

pytestmark = pytest.mark.skipif(
    os.getenv("DM_TEST_GAME") != "1", reason="Requires Java 25, game installation and accepted EULA"
)


def test_preset_enchantments_match_server():
    # /item replace accepts combinations that cannot be made in survival.
    with ZipFile(GAME / "server.jar") as bundle:
        server = next(
            n
            for n in bundle.namelist()
            if n.startswith("META-INF/versions/") and n.endswith(".jar")
        )
        jar = io.BytesIO(bundle.read(server))
    with ZipFile(jar) as data:

        def read(path):
            return json.loads(data.read(f"data/minecraft/{path}.json"))

        def members(kind, ref):
            if isinstance(ref, list):
                return set().union(*(members(kind, r) for r in ref))
            if ref.startswith("#"):
                tag = ref.removeprefix("#minecraft:")
                return members(kind, read(f"tags/{kind}/{tag}")["values"])
            return {ref.removeprefix("minecraft:")}

        for kit in presets():
            for stack in kit["inventory"].values():
                enchants = stack["enchantments"]
                for key, level in enchants.items():
                    definition = read(f"enchantment/{key}")
                    assert level <= definition["max_level"]
                    assert stack["id"] in members("item", definition["supported_items"])
                    conflicts = members("enchantment", definition.get("exclusive_set", []))
                    assert not (conflicts - {key}) & enchants.keys()


def check_stack(actual, expected):
    if expected is None:
        assert actual["id"] == "air" and not actual["count"]
        return
    assert (actual["id"], actual["count"]) == (expected["id"], expected["count"])
    # The bridge records the server's component patch, including registry keys.
    components = actual["components"]
    levels = re.findall(r"enchantment / minecraft:(\w+)\]=[^}]+}=>(\d+)", components)
    assert {name: int(level) for name, level in levels} == expected["enchantments"]
    potions = re.findall(r"potion / minecraft:(\w+)\]", components)
    assert potions == ([expected["potion"]] if expected["potion"] else [])


@pytest.mark.parametrize("kit", presets(), ids=lambda s: s["name"])
def test_spawn_and_actions(kit):
    from deepmine.protocol import player_view

    with closing(Game(kit, 314)) as game:
        assert len(game.frame["players"]) == 2
        expected = kit["inventory"]

        def icon(key):
            stack = expected.get(key, {"id": "air", "count": 0})
            return {"icon": stack["id"], "count": stack["count"]}

        for i in range(2):
            hud = player_view(game.frame, i)["hud"]
            assert hud["hotbar"] == [icon(str(n)) for n in range(9)]
            assert hud["offhand"] == icon("offhand")
        for side in game.frame["players"]:
            assert side["selected"] == 0
            check_stack(side["main"], expected["0"])
            check_stack(side["offhand"], expected.get("offhand"))
            for name, stack in zip(("head", "chest", "legs", "feet"), side["armor"], strict=True):
                check_stack(stack, expected[name])
            assert len(side["inventory"]) == 36
            for i, stack in enumerate(side["inventory"]):
                check_stack(stack, expected.get(str(i)))
        # Compare the actual menu order used by number-key swaps with the dashboard.
        game.step([{"inventory": True}] * 2)
        for i in range(2):
            screen = player_view(game.frame, i)
            assert screen["items"] == [icon(str(n)) for n in [*range(9, 36), *range(9)]]
            assert screen["armor"] == [icon(slot) for slot in ("head", "chest", "legs", "feet")]
            assert screen["offhand"] == icon("offhand")
        game.step([{"inventory": True}] * 2)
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


def duel(name, **overrides):
    kit = next(s for s in presets() if s["name"] == name)
    return closing(Game(dict(kit, **overrides), 314))


def play(game, red=None, blue=None, *, ticks=1):
    actions = [(a or Action()).model_dump() for a in (red, blue)]
    for _ in range(ticks):
        game.step(actions)
    return game.frame


def test_crystal_anchor_totems_and_mending():
    with duel("Crystal", health=1, regen=False) as game:
        play(game, ticks=65)  # Allow spawn protection to expire.
        # Place obsidian and an anchor two blocks ahead, then aim at the top faces.
        play(game, Action(slot=2, mouseY=260, use=True), Action(slot=6, mouseY=260, use=True))
        play(game, ticks=4)
        play(game, Action(slot=3, mouseY=-147, use=True), Action(slot=7, mouseY=-147, use=True))
        frame = play(game, ticks=4)
        assert any(e["type"] == "end_crystal" for e in frame["entities"])
        assert frame["players"][1]["main"]["count"] == 63  # One glowstone charge.
        play(game, Action(slot=1, mouseY=-113, attack=True), Action(slot=1, use=True))
        frame = play(game, ticks=4)
        assert not any(e["type"] == "end_crystal" for e in frame["entities"])
        assert all(frame["alive"])
        for p in frame["players"]:
            assert p["offhand"]["id"] == "air" and p["absorption"] > 0
        damage = sum(piece["wear"] for piece in frame["players"][0]["armor"])
        assert damage > 0
        play(game, Action(slot=8, mouseY=600, use=True))
        red = play(game, ticks=24)["players"][0]
        assert red["main"]["count"] == 63
        assert sum(piece["wear"] for piece in red["armor"]) < damage
        play(game, Action(slot=9, swap=True), Action(slot=9, swap=True))
        for p in play(game, ticks=3)["players"]:
            assert p["offhand"]["id"] == "totem_of_undying"
            assert p["inventory"][8]["id"] == "air"


def test_healing_and_buff_splashes():
    with duel("Netherite pot", health=5, regen=False) as game:
        play(game, ticks=12)
        play(game, Action(slot=5, mouseY=600, use=True), Action(slot=6, mouseY=600, use=True))
        assert [p["health"] for p in play(game, ticks=12)["players"]] == [13, 13]
        # Hover storage slots 23 and 24 and press the corresponding hotbar keys.
        play(game, Action(inventory=True), Action(inventory=True))
        play(game, Action(mouseX=18, slot=5), Action(mouseX=36, slot=6))
        play(game, Action(inventory=True), Action(inventory=True))
        play(game, Action(use=True), Action(use=True))
        red, blue = play(game, ticks=12)["players"]
        assert any("strength x 2" in e for e in red["effects"])
        assert any("speed x 2" in e for e in blue["effects"])


@pytest.mark.parametrize(
    "name, distance, in_range", [("Spear", 24, False), ("Spear & Mace", 4, True)]
)
def test_spear_jab_and_lunge(name, distance, in_range):
    with duel(name, distance=distance) as game:
        start = play(game, ticks=60)["players"][0]["pos"][0]
        frame = play(game, Action(attack=True))
        assert (frame["damage"][0] > 0) == in_range
        assert any(h["credited"] and h["source"] == "spear" for h in frame["hits"]) == in_range
        # A jab lunges even on a miss. Further clicks during cooldown cannot repeat it.
        red = play(game, Action(attack=True), ticks=6)["players"][0]
        assert 2 < red["pos"][0] - start < 4
        assert 0 < red["cooldown"] < 1


def test_wind_charge_mace_smash():
    with duel("Mace", distance=4, regen=False) as game:
        play(game, ticks=60)
        play(game, Action(forward=1), ticks=12)
        play(game, ticks=8)
        play(game, Action(slot=2, use=True, jump=True, mouseY=600))
        play(game, Action(slot=1, mouseY=-120))
        # Track Blue as the wind charge pushes the two players apart.
        for _ in range(45):
            red, blue = game.frame["players"]
            dx = blue["pos"][0] - red["pos"][0]
            dy = red["pos"][1] - blue["pos"][1]
            target = math.degrees(math.atan2(dy + 0.66, dx))
            frame = play(
                game,
                Action(
                    attack=red["fall"] > 1.5,
                    mouseY=max(-600, min(600, round((target - red["pitch"]) / 0.15))),
                    forward=int(dx > 2.05),
                ),
            )
            if any(h["credited"] and h["source"] == "mace_smash" for h in frame["hits"]):
                assert frame["damage"][0] > 0
                return
        pytest.fail("The falling mace attack never hit the opponent")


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
