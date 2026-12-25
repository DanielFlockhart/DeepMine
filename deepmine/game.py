"""One isolated server process per world. Only the worker can send setup commands."""

import contextlib
import json
import math
import os
import random
import re
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import lobby
from .protocol import PROTOCOL, Action, player_view, spar
from .rules import outcome
from .store import ROOT

GAME = Path(os.getenv("DM_GAME", ".local/game")).resolve()


def terrain(s, seed):
    rng = random.Random(seed)
    k = s["terrain"]
    r = s["size"] // 2
    h = s["elevation"]
    blocks = []
    for x in range(-r, r):
        for z in range(-r, r):
            spawn = abs(abs(x) - s["distance"] // 2) <= 2 and abs(z) <= 2
            d = math.hypot(abs(x) - s["distance"] // 2, z)
            y = 0
            block = {
                "nether": "netherrack",
                "end": "end_stone",
                "water": "sand",
                "caves": "stone",
                "canyon": "terracotta",
            }.get(k, "grass_block")
            if not spawn:
                if k in ["islands", "bridges"] and d > 5 and abs(z) > (1 if k == "bridges" else -1):
                    continue
                if k == "water":
                    y = -3
                if k == "hills":
                    y = round(h * math.sin(x / 6) * math.sin(z / 6))
                if k == "canyon":
                    y = min(h, max(0, abs(z) - 3))
                if k == "towers" and x % 10 < 3 and z % 10 < 3:
                    y = h
                if k == "ruins" and x % 7 == 0 and z % 9 < 5:
                    y = rng.randint(1, 4)
                if k == "caves":
                    blocks.append([x, 7, z, 9, "stone"])
                if rng.randrange(100) < s["cover"] and k not in ["water", "islands", "bridges"]:
                    blocks.append(
                        [
                            x,
                            y + 1,
                            z,
                            y + (4 if k == "forest" else 1),
                            "oak_log" if k == "forest" else "stone",
                        ]
                    )
                    if k == "forest":
                        blocks.append([x, y + 5, z, y + 5, "oak_leaves"])
            if y < 0 and k == "water":
                blocks.append([x, y + 1, z, 0, "water"])
            # Keep raised towers connected to the arena floor, even above jump height.
            bottom = -3 if k == "towers" else y - 3
            blocks.append([x, bottom, z, y - 1, "stone"])
            blocks.append([x, y, z, y, block])
    return blocks


def commands(s):
    dim = s["dimension"]
    cmds = [
        "difficulty " + s["difficulty"],
        "time set " + str(s["time"]),
        "weather " + s["weather"],
        "gamerule minecraft:natural_health_regeneration " + str(s["regen"]).lower(),
        "gamerule minecraft:advance_time false",
        "gamerule minecraft:advance_weather false",
        "gamerule minecraft:spawn_mobs false",
        "worldborder center 0 0",
        "worldborder set " + str(s["size"]),
    ]
    for i, name in enumerate(["Red", "Blue"]):
        x = (2 * i - 1) * (s["distance"] // 2) + 0.5
        cmds += [
            f"execute in minecraft:{dim} run tp {name} {x} 101 0.5 {180 * i - 90} 0",
            f"gamemode survival {name}",
            f"clear {name}",
        ]
        for slot, it in s["inventory"].items():
            target = (
                "weapon.offhand"
                if slot == "offhand"
                else "armor." + slot
                if not slot.isdigit()
                else "hotbar." + slot
                if int(slot) < 9
                else "inventory." + str(int(slot) - 9)
            )
            components = []
            if it["potion"]:
                components.append('potion_contents={potion:"minecraft:' + it["potion"] + '"}')
            if it["enchantments"]:
                components.append("enchantments=" + json.dumps(it["enchantments"]))
            item = it["id"] + ("[" + ",".join(components) + "]" if components else "")
            cmds.append(f"item replace entity {name} {target} with {item} {it['count']}")
        for effect, level in s["effects"].items():
            cmds.append(f"effect give {name} {effect} infinite {level}")
    return cmds


class Game:
    @staticmethod
    def spectators():
        names = os.getenv("DM_SPECTATORS", "")
        if not names:
            return None
        if any(
            not re.fullmatch("[A-Za-z0-9_]{1,16}", n) or n.lower() in ("red", "blue")
            for n in names.split(",")
        ):
            raise RuntimeError("Set DM_SPECTATORS to comma-separated Minecraft names")
        port = int(os.getenv("DM_SPECTATOR_PORT", "25565"))
        wait = int(os.getenv("DM_JOIN_SECONDS", "30"))
        if not (1024 <= port <= 65535 and 0 <= wait <= 120):
            raise RuntimeError("Invalid spectator port or join window")
        return dict(address=f"127.0.0.1:{port}", wait=wait)

    def __init__(self, s, seed, spectators=None, *, check_seconds=0):
        if check_seconds and (not spectators or not 1 <= check_seconds <= 1800):
            raise ValueError("Spectator check needs an online server and a 1-1800 second timeout")
        self.scenario = s
        self.blocks = terrain(s, seed)
        self.stack = contextlib.ExitStack()
        try:
            path = Path(self.stack.enter_context(tempfile.TemporaryDirectory(dir=ROOT)))
            for directory in ["libraries", "versions", ".fabric"]:
                (GAME / directory).mkdir(exist_ok=True)
            for name in [
                "mods",
                "libraries",
                "server.jar",
                "fabric-server-launch.jar",
                "versions",
                ".fabric",
            ]:
                source = GAME / name
                if source.exists():
                    try:
                        (path / name).symlink_to(source, target_is_directory=source.is_dir())
                    except OSError:
                        if os.name != "nt":
                            raise
                        (shutil.copytree if source.is_dir() else shutil.copy2)(source, path / name)
            if not (GAME / "eula.txt").is_file():
                raise RuntimeError("Run bridge/setup.py with EULA acceptance")
            shutil.copy(GAME / "eula.txt", path)
            sock = self.stack.enter_context(socket.socket())
            sock.bind(("127.0.0.1", 0))
            sock.listen()
            sock.settimeout(1)
            self.lobby = lobby.host() if spectators and os.getenv("DM_ARENA_IP") else None
            bind = lobby.arena_ip(os.environ["DM_ARENA_IP"]) if self.lobby else "127.0.0.1"
            (path / "server.properties").write_text(f"""server-ip={bind}
accepts-transfers={str(bool(self.lobby)).lower()}
server-port={spectators["address"].split(":")[1] if spectators else 0}
online-mode={str(bool(spectators)).lower()}
gamemode=spectator
hide-online-players=true
enable-rcon=false
enable-query=false
enable-command-block=false
allow-flight=true
level-type=minecraft:flat
generator-settings={{"biome":"minecraft:plains","layers":[{{"block":"minecraft:bedrock","height":1}}]}}
generate-structures=false
level-seed={seed}
max-tick-time=-1
pause-when-empty-seconds=-1
view-distance=5
simulation-distance=5
spawn-protection=0
""")
            log = self.stack.enter_context(open(ROOT / "server.log", "w"))
            p = subprocess.Popen(
                [
                    "java",
                    "-Xmx3G",
                    "-Dfabric.installer.server.gameJar=server.jar",
                    "-Ddm.lobby=" + (self.lobby or ""),
                    "-Ddm.viewers=" + (os.environ["DM_SPECTATORS"] if spectators else ""),
                    "-Ddm.join=" + str(spectators["wait"] if spectators else 0),
                    f"-Ddm.spectatorCheck={check_seconds}",
                    f"-Ddm.port={sock.getsockname()[1]}",
                    "-jar",
                    "fabric-server-launch.jar",
                    "nogui",
                ],
                cwd=path,
                stdout=log,
                stderr=subprocess.STDOUT,
            )

            def close():
                if p.poll() is None:
                    p.kill()
                p.wait()

            self.stack.callback(close)
            deadline = time.monotonic() + 180
            while True:
                try:
                    conn, _ = sock.accept()
                    break
                except TimeoutError:
                    if p.poll() is not None or time.monotonic() > deadline:
                        raise RuntimeError("Minecraft startup failed, see server.log")
            self.stack.enter_context(conn)
            conn.settimeout(180 + check_seconds + (spectators["wait"] if spectators else 0))
            self.file = self.stack.enter_context(conn.makefile("rwb"))
            self.frame = self.request(dict(scenario=s, blocks=self.blocks, commands=commands(s)))
            if "error" in self.frame:
                raise RuntimeError(self.frame["error"])
            if self.frame.pop("protocol", None) != PROTOCOL:
                raise RuntimeError("Minecraft bridge requires v2. Rebuild it with bridge/setup.py.")
            catalog = self.frame.pop("catalog")
            (ROOT / "catalog.json").write_text(json.dumps(catalog))
            if any(i["id"] not in catalog for i in s["inventory"].values()):
                raise ValueError("Unknown Minecraft item")
        except BaseException:
            self.close()
            raise

    def request(self, msg):
        self.file.write(json.dumps(msg).encode() + b"\n")
        self.file.flush()
        return json.loads(self.file.readline())

    def step(self, actions):
        if len(actions) != 2:
            raise ValueError("Both fighters need controls")
        controls = [
            Action.model_validate(a).checked(self.frame["observations"][i]["screen"])
            for i, a in enumerate(actions)
        ]
        self.frame = self.request(dict(actions=controls))
        return self.frame

    def return_viewers(self):
        if self.lobby:
            with contextlib.suppress(OSError, ValueError):
                self.file.flush()
                if self.request({"returnToLobby": True}).get("sent"):
                    time.sleep(1)

    def close(self):
        self.stack.close()


@contextlib.contextmanager
def practice(directory, c):
    import grpc
    from google.protobuf.json_format import MessageToDict
    from google.protobuf.struct_pb2 import Struct

    game = None
    steps = 0
    done = False

    def play(req, ctx):
        nonlocal game, steps, done
        try:
            data = MessageToDict(req)
        except ValueError:
            ctx.abort(grpc.StatusCode.INVALID_ARGUMENT, "Expected finite numbers")
        if set(data) == {"reset"}:
            index = data["reset"]
            if (
                type(index) not in (int, float)
                or not 0 <= index < len(c["scenarios"])
                or int(index) != index
            ):
                ctx.abort(grpc.StatusCode.INVALID_ARGUMENT, "Unknown scenario")
            if game is not None:
                game.close()
                game = None
            game = Game(c["scenarios"][int(index)], secrets.randbits(52))
            steps, done = 0, False
        elif set(data) == {"action"} and isinstance(data["action"], dict):
            if game is None or done:
                ctx.abort(grpc.StatusCode.FAILED_PRECONDITION, "Reset first")
            screen = player_view(game.frame, 0)["screen"]
            try:
                controls = Action.model_validate(data["action"]).checked(screen)
            except ValueError:
                ctx.abort(grpc.StatusCode.INVALID_ARGUMENT, "Invalid controls for this screen")
            game.step([controls, spar(player_view(game.frame, 1))])
            steps += 1
            done = steps >= game.scenario["ticks"] or not all(game.frame["alive"])
        else:
            ctx.abort(grpc.StatusCode.INVALID_ARGUMENT, "Send reset or one action")

        response = {"observation": player_view(game.frame, 0), "done": done}
        if done:
            winner, _ = outcome(game.frame["alive"], game.frame["damage"])
            response["result"] = {0: "win", 1: "loss", None: "draw"}[winner]
        out = Struct()
        out.update(response)
        return out

    def dispatch(req, ctx):
        # gRPC's default error includes exception text. Never reflect a failing
        # bridge frame, a setup command or a server-side validation error.
        try:
            return play(req, ctx)
        except Exception:
            if ctx.code() is not None:
                raise
            ctx.abort(grpc.StatusCode.INTERNAL, "Practice unavailable")

    executor = ThreadPoolExecutor(max_workers=1)
    server = grpc.server(executor, maximum_concurrent_rpcs=1)
    server.add_generic_rpc_handlers(
        (
            grpc.method_handlers_generic_handler(
                "deepmine.Practice",
                {
                    "Play": grpc.unary_unary_rpc_method_handler(
                        dispatch,
                        request_deserializer=Struct.FromString,
                        response_serializer=Struct.SerializeToString,
                    )
                },
            ),
        )
    )
    path = directory / "game.sock"
    server.add_insecure_port("unix:" + str(path))
    server.start()
    path.chmod(0o666)
    try:
        yield
    finally:
        server.stop(0).wait()
        executor.shutdown(wait=True)
        if game is not None:
            game.close()
