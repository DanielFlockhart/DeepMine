"""Run a persistent vanilla Java lobby. Only live finals receive game traffic."""

import asyncio
import contextlib
import json
import os
import signal
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

from . import lobby

LOBBY_PORT = 25565
GAME_PORT = 25565


def fetch():
    endpoint = os.environ["DM_LOBBY_API"].rstrip("/")
    url = urlparse(endpoint)
    if url.scheme != "https" or not url.hostname or not url.hostname.endswith(".run.app"):
        raise ValueError("Expected a Cloud Run origin")
    token = requests.get(
        "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/identity",
        params={"audience": lobby.audience()},
        headers={"Metadata-Flavor": "Google"},
        timeout=3,
    )
    token.raise_for_status()
    response = requests.get(
        endpoint + "/api/lobby/directory",
        headers={"X-DeepMine-Lobby": "Bearer " + token.text},
        timeout=5,
        allow_redirects=False,
    )
    response.raise_for_status()
    return response.json()


def clean(title):
    return " ".join(title.split())[:48]


def plaza():
    yield from [
        "difficulty peaceful",
        "gamerule minecraft:pvp false",
        "gamerule minecraft:spawn_mobs false",
        "gamerule minecraft:advance_time false",
        "gamerule minecraft:advance_weather false",
        "time set 6000",
        "weather clear",
        "worldborder center 0 0",
        "worldborder set 42",
        "fill -21 0 -21 21 0 21 minecraft:polished_deepslate",
        "fill -19 0 -19 19 0 19 minecraft:polished_andesite",
        "fill -15 0 -15 15 0 15 minecraft:smooth_quartz",
        "fill -12 0 -12 12 0 12 minecraft:deepslate_tiles",
        "fill -1 0 -15 1 0 15 minecraft:oxidized_copper",
        "fill -15 0 -1 15 0 1 minecraft:oxidized_copper",
        "fill -2 0 -2 2 0 2 minecraft:sea_lantern",
        "setworldspawn 0 1 6 180 0",
        "gamerule minecraft:respawn_radius 0",
        "scoreboard objectives add watch trigger",
        "scoreboard objectives add schedule trigger",
    ]
    for x in (-14, 14):
        for z in (-14, 14):
            yield f"fill {x} 1 {z} {x} 6 {z} minecraft:quartz_pillar"
            yield f"setblock {x} 7 {z} minecraft:sea_lantern"
            yield f"fill {x - 1} 8 {z - 1} {x + 1} 8 {z + 1} minecraft:dark_prismarine"
    for x, color in [(-6, "red"), (6, "blue")]:
        yield f"fill {x - 1} 1 -10 {x + 1} 4 -10 minecraft:{color}_concrete"
        yield f"setblock {x} 5 -10 minecraft:sea_lantern"


def instructions(host, board, ready):
    live = board.get("live") if ready else None
    if live:
        banner = f"{clean(live['title'])} | Round {int(live['round'])} | /trigger watch"
    else:
        banner = "DeepMine | Waiting for a final | /trigger schedule"
    yield "title @a actionbar " + json.dumps({"text": banner, "color": "aqua"}, ensure_ascii=False)
    events = board.get("events", [])[:10]
    for event in events or [dict(title="No competitions listed", phase="")]:
        label = f"{clean(event['title'])}  {clean(event['phase'])}"
        yield "tellraw @a[scores={schedule=1..}] " + json.dumps({"text": label}, ensure_ascii=False)
    yield "scoreboard players reset @a[scores={schedule=1..}] schedule"
    if live:
        yield f"transfer {host} {lobby.PORT} @a[scores={{watch=1..}}]"
    else:
        yield 'tellraw @a[scores={watch=1..}] {"text":"No final is accepting spectators yet."}'
    yield "scoreboard players reset @a[scores={watch=1..}] watch"
    yield "scoreboard players enable @a watch"
    yield "scoreboard players enable @a schedule"


async def pipe(reader, writer):
    while data := await asyncio.wait_for(reader.read(65536), 90):
        writer.write(data)
        await asyncio.wait_for(writer.drain(), 15)


class Relay:
    def __init__(self):
        self.address = None
        self.expires = 0
        self.connections = 0

    def current(self):
        return self.address if time.monotonic() < self.expires else None

    async def refresh(self, live):
        address = lobby.arena_ip(live["address"]) if live else None
        if address:
            try:
                _, stream = await asyncio.wait_for(asyncio.open_connection(address, GAME_PORT), 2)
                stream.close()
                await stream.wait_closed()
            except (OSError, TimeoutError):
                address = None
        self.address = address
        self.expires = time.monotonic() + 15

    async def accept(self, reader, writer):
        address = self.current()
        if not address or self.connections >= 32:
            writer.close()
            return
        self.connections += 1
        backend = None
        tasks = []
        try:
            source, backend = await asyncio.wait_for(asyncio.open_connection(address, GAME_PORT), 4)
            tasks = [
                asyncio.create_task(pipe(reader, backend)),
                asyncio.create_task(pipe(source, writer)),
            ]
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        except (OSError, TimeoutError):
            pass
        finally:
            self.connections -= 1
            for task in tasks:
                task.cancel()
            writer.close()
            if backend:
                backend.close()
            await asyncio.gather(*tasks, return_exceptions=True)


def configure(path, bind):
    if (
        not (path / "eula.txt").exists()
        or "eula=true" not in (path / "eula.txt").read_text().splitlines()
    ):
        raise RuntimeError("Minecraft EULA acceptance required")
    allowed = lobby.names()
    flag = str(bool(allowed)).lower()
    (path / "server.properties").write_text(f"""server-ip={bind}
server-port={LOBBY_PORT}
online-mode=true
accepts-transfers=true
white-list={flag}
enforce-whitelist={flag}
enforce-secure-profile=true
gamemode=adventure
force-gamemode=true
level-name=plaza
level-type=minecraft:flat
generator-settings={{"biome":"minecraft:plains","layers":[{{"block":"minecraft:bedrock","height":1}},{{"block":"minecraft:stone","height":62}},{{"block":"minecraft:grass_block","height":1}}]}}
generate-structures=false
motd=DeepMine | /trigger schedule | /trigger watch
view-distance=5
simulation-distance=4
max-players=24
hide-online-players=true
pause-when-empty-seconds=30
enable-rcon=false
enable-query=false
spawn-protection=24
""")
    # Rebuild from the deployment's explicit list so revoked access cannot persist.
    (path / "whitelist.json").write_text("[]")
    return allowed


async def run(stop=None):
    home = Path(os.environ["DM_LOBBY_DATA"]).resolve()
    host = lobby.host()
    if not host:
        raise ValueError("Supply the static lobby address")
    bind = os.getenv("DM_LOBBY_BIND", "127.0.0.1")
    allowed = configure(home, bind)
    process = await asyncio.create_subprocess_exec(
        "java",
        "-Xms512M",
        "-Xmx" + os.getenv("DM_LOBBY_RAM", "2G"),
        "-jar",
        "server.jar",
        "nogui",
        cwd=home,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    managed = stop is None
    if managed:
        stop = asyncio.Event()
    ready = asyncio.Event()
    chunks = asyncio.Event()
    loop = asyncio.get_running_loop()
    if managed:
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, stop.set)

    async def logs():
        while raw := await process.stdout.readline():
            line = raw.decode(errors="replace").strip()
            if "Done (" in line and "For help" in line:
                ready.set()
            if "DeepMine_plaza_loaded" in line and "Server thread/INFO" in line:
                chunks.set()
            if "No entity was found" not in line and "No player was found" not in line:
                print(line, flush=True)
        ready.set()
        stop.set()

    async def commands(lines):
        process.stdin.write(("\n".join(lines) + "\n").encode())
        await process.stdin.drain()

    async def poll():
        while not stop.is_set():
            try:
                board = await asyncio.to_thread(fetch)
                await relay.refresh(board.get("live"))
                view.update(board)
            except Exception as exc:
                print("Lobby feed unavailable", type(exc).__name__, flush=True)
                relay.address = None
                view.clear()
            await asyncio.sleep(5 if relay.current() or view.get("events") else 30)

    view = {}
    relay = Relay()
    reader = asyncio.create_task(logs())
    feed = None
    try:
        await asyncio.wait_for(ready.wait(), 180)
        if stop.is_set():
            raise RuntimeError("Lobby server startup failed")
        await commands(["forceload add -21 -21 21 21"])
        for _ in range(40):
            await commands(
                [
                    "execute if loaded -21 0 -21 if loaded 21 0 21 if loaded 21 0 -21 if loaded -21 0 21 run say DeepMine_plaza_loaded"
                ]
            )
            try:
                await asyncio.wait_for(chunks.wait(), 0.5)
                break
            except TimeoutError:
                pass
        if not chunks.is_set():
            raise RuntimeError("Lobby chunks did not load")
        await commands([*plaza(), *(f"whitelist add {name}" for name in allowed)])
        feed = asyncio.create_task(poll())
        async with await asyncio.start_server(relay.accept, bind, lobby.PORT):
            print("DeepMine lobby ready", flush=True)
            while not stop.is_set():
                await commands(
                    "execute if entity @a run " + s
                    for s in instructions(host, view, relay.current())
                )
                await asyncio.sleep(1)
    finally:
        if feed:
            feed.cancel()
        if process.returncode is None:
            with contextlib.suppress(BrokenPipeError, ConnectionError):
                await commands(["stop"])
            try:
                await asyncio.wait_for(process.wait(), 60)
            except TimeoutError:
                process.kill()
                await process.wait()
        await reader
    if process.returncode:
        raise RuntimeError("Lobby exited unexpectedly")


if __name__ == "__main__":
    asyncio.run(run())
