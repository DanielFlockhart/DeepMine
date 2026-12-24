import asyncio
import ipaddress
import json
import os
import shutil
import socket
import time

import pytest

from deepmine import game, lobby, lobby_server
from deepmine.rules import presets


def test_access_and_commands(monkeypatch, tmp_path):
    with pytest.raises(RuntimeError, match="EULA"):
        lobby_server.configure(tmp_path, "127.0.0.1")
    (tmp_path / "eula.txt").write_text("eula=true\n")
    for bad in ("", "Red", "user\nop user", "Name,"):
        monkeypatch.setenv("DM_LOBBY_NAMES", bad)
        with pytest.raises(ValueError):
            lobby_server.configure(tmp_path, "127.0.0.1")
    for names, flag in [("*", "false"), ("Player1,Player2", "true")]:
        monkeypatch.setenv("DM_LOBBY_NAMES", names)
        lobby_server.configure(tmp_path, "127.0.0.1")
        props = (tmp_path / "server.properties").read_text()
        assert "online-mode=true" in props and "accepts-transfers=true" in props
        assert "white-list=" + flag in props and "enable-rcon=false" in props
    board = dict(
        live=dict(title='Cup"\nop bad', round=1), events=[dict(title="Cup\nstop", phase="Open")]
    )
    for ready in (False, True):
        commands = list(lobby_server.instructions("192.0.2.2", board, ready))
        assert all("\n" not in cmd for cmd in commands)
        assert ("transfer 192.0.2.2 25566 @a[scores={watch=1..}]" in commands) == ready


def test_relay():
    for ip in (
        "127.0.0.1",
        "169.254.169.254",
        "10.82.0.2",
        "10.81.0.1",
        "10.81.0.255",
        "example.org",
    ):
        with pytest.raises(ValueError):
            lobby.arena_ip(ip)
    relay = lobby_server.Relay()
    relay.address = lobby.arena_ip("10.81.0.2")
    assert relay.current() is None
    relay.expires = time.monotonic() + 1
    assert relay.current() == "10.81.0.2"
    asyncio.run(relay.refresh(None))
    assert relay.current() is None


def status(port):
    def varint(stream):
        value = 0
        for i in range(5):
            raw = stream.read(1)
            if not raw:
                raise EOFError
            value |= (raw[0] & 127) << (i * 7)
            if raw[0] < 128:
                return value
        raise ValueError("Invalid Minecraft status packet")

    with socket.create_connection(("127.0.0.1", port), timeout=3) as s, s.makefile("rb") as stream:
        hello = b"\x00\x8b\x06\x09localhost" + port.to_bytes(2, "big") + b"\x01"
        s.sendall(bytes([len(hello)]) + hello + b"\x01\x00")
        assert 0 < varint(stream) < 1 << 20 and varint(stream) == 0
        info = json.loads(stream.read(varint(stream)))
        assert info["version"]["name"] == "26.4.1"
        return info["description"]


@pytest.mark.skipif(
    os.getenv("DM_TEST_GAME") != "1" or os.name != "posix",
    reason="Requires Linux, Java 25 and installed game with accepted EULA",
)
def test_lobby_and_arena(tmp_path, monkeypatch):
    """Exercise both real Java listeners with a synthetic directory on loopback."""
    for filename in ("server.jar", "eula.txt"):
        shutil.copy(game.GAME / filename, tmp_path)
    for key, value in dict(
        DM_LOBBY_DATA=str(tmp_path),
        DM_LOBBY_IP="127.0.0.1",
        DM_LOBBY_BIND="127.0.0.1",
        DM_LOBBY_NAMES="Steve",
        DM_ARENA_IP="127.0.0.2",
        DM_SPECTATORS="Steve",
        DM_JOIN_SECONDS="16",
        DM_SPECTATOR_PORT="25565",
    ).items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(lobby, "SUBNET", ipaddress.ip_network("127.0.0.0/24"))
    board = dict(
        events=[dict(title="Winter Sword", phase="Finals")],
        live=dict(title="Winter Sword", round=1, address="127.0.0.2"),
    )
    monkeypatch.setattr(lobby_server, "fetch", lambda: board)

    async def check():
        stop = asyncio.Event()
        task = asyncio.create_task(lobby_server.run(stop))
        try:
            for _ in range(240):
                if task.done():
                    await task
                    pytest.fail("Lobby exited")
                allow = tmp_path / "whitelist.json"
                if allow.exists() and "Steve" in allow.read_text():
                    break
                await asyncio.sleep(0.5)
            else:
                pytest.fail("No lobby allowlist")
            assert "DeepMine" in str(await asyncio.to_thread(status, 25565))
            job = asyncio.create_task(
                asyncio.to_thread(game.Game, presets()[0], 14, game.Game.spectators())
            )
            try:
                while not job.done():
                    try:
                        assert "DeepMine" not in str(await asyncio.to_thread(status, 25566))
                        break
                    except (OSError, EOFError):
                        await asyncio.sleep(0.5)
                else:
                    await job
                    pytest.fail("No arena response before duel")
                duel = await job
                assert duel.step([game.Action().checked(duel.scenario)] * 2)["alive"] == [
                    True,
                    True,
                ]
                duel.return_viewers()
            finally:
                (await job).close()
        finally:
            stop.set()
            await task

    asyncio.run(check())
    assert (tmp_path / "plaza" / "level.dat").exists()
