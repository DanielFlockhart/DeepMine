"""Serial, single-machine worker. Never put the Docker socket inside the API."""

import contextlib
import fcntl
import hashlib
import json
import math
import os
import platform
import queue
import select
import subprocess
import tempfile
import threading
import time
import traceback
from pathlib import Path

from .game import GAME, Action, Game, practice
from .rules import lock, outcome
from .store import ROOT, transaction


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=120).strip()


def profile():
    gpu = os.getenv("DM_GPU", "")
    ident = (
        subprocess.check_output(
            [
                "nvidia-smi",
                "-i",
                gpu,
                "--query-gpu=uuid,name,driver_version",
                "--format=csv,noheader",
            ],
            text=True,
        ).strip()
        if gpu
        else "CPU rehearsal"
    )
    return dict(
        gpu=gpu,
        device=ident,
        cpu=os.getenv("DM_CORES", "0-1"),
        ram=os.getenv("DM_RAM", "4g"),
        machine=platform.node(),
        minecraft="26.4.1",
        loader="0.20.1",
        carpet="26.4.1",
        docker=docker("version", "--format", "{{.Server.Version}}"),
        bridge=hashlib.sha256((GAME / "mods/deepmine.jar").read_bytes()).hexdigest(),
    )


def container_args(p):
    return [
        "--label",
        "deepmine.job=1",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        "--pids-limit=256",
        "--tmpfs=/tmp:size=512m",
        "--shm-size=256m",
        "--cpuset-cpus=" + p["cpu"],
        "--memory=" + p["ram"],
        "--memory-swap=" + p["ram"],
        "--log-driver=none",
    ] + (["--gpus=device=" + p["gpu"]] if p["gpu"] else [])


def update(cid, **fields):
    with transaction() as d:
        d["cups"][cid].update(fields)


def checkpoint(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
        raise RuntimeError("Missing regular checkpoint /output/model")
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_lines(stream, q):
    try:
        while line := stream.readline(65537):
            if len(line) > 65536:
                break
            q.put((time.monotonic(), line))
    finally:
        q.put((time.monotonic(), None))


def spawn(args):
    p = subprocess.Popen(
        ["docker", "start", "-ai", args],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    q = queue.Queue(128)
    threading.Thread(target=read_lines, args=(p.stdout, q), daemon=True).start()
    return p, q


def enforce_quota(base):
    total = 0
    for path in base.rglob("*"):
        if not path.is_symlink() and path.is_file():
            total += path.stat().st_size
            if total > int(os.getenv("DM_OUTPUT_BYTES", 2**33)):
                raise RuntimeError("Output quota exceeded")


def train(c, name, e):
    base = ROOT / c["id"] / name
    base.mkdir(parents=True, exist_ok=True)
    base.chmod(0o777)

    def save():
        with transaction() as d:
            d["cups"][c["id"]]["entries"][name] = e

    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        folder = Path(temp)
        folder.chmod(0o755)
        (folder / "scenarios.json").write_text(json.dumps(c["scenarios"]))
        cmd = e["training"]
        job = docker(
            "create",
            "-i",
            *container_args(c["profile"]),
            "-v",
            f"{base}:/output",
            "-v",
            f"{folder}:/practice:ro",
            "-e",
            f"DM_SECONDS={c['seconds'] - e['elapsed']}",
            "--entrypoint",
            cmd[0],
            e["image"],
            *cmd[1:],
        )
        try:
            with practice(folder, c):
                prior = e["elapsed"]
                e["status"] = "Training"
                save()
                start = last = time.monotonic()
                proc, q = spawn(job)
                try:
                    while True:
                        elapsed = prior + time.monotonic() - start
                        if elapsed >= c["seconds"]:
                            break
                        try:
                            _, line = q.get(timeout=min(0.5, c["seconds"] - elapsed))
                            if not line:
                                if proc.wait(timeout=3):
                                    raise RuntimeError("Training failed")
                                break
                            text = line.decode(errors="replace").strip()
                            if text.startswith("DM_METRIC "):
                                data = json.loads(text[10:])
                                if (
                                    not isinstance(data, dict)
                                    or len(data) > 32
                                    or not all(
                                        type(v) in [float, int] and math.isfinite(v)
                                        for v in data.values()
                                    )
                                ):
                                    raise ValueError("Invalid metric")
                                e["metrics"] = (e["metrics"] + [{**data, "seconds": elapsed}])[
                                    -500:
                                ]
                            else:
                                e["logs"] = (e["logs"] + [text[:500]])[-100:]
                        except queue.Empty:
                            pass
                        if time.monotonic() - last > 1:
                            last = time.monotonic()
                            e["elapsed"] = min(c["seconds"], prior + last - start)
                            save()
                            enforce_quota(base)
                finally:
                    e["elapsed"] = min(c["seconds"], prior + time.monotonic() - start)
                    if proc.poll() is None:
                        docker("kill", job)
                    proc.wait(timeout=10)
                    save()
        finally:
            docker("rm", "-f", job)
    enforce_quota(base)
    e.update(status="Frozen", hash=checkpoint(base / "model"))
    save()


class Agent:
    def __init__(self, c, name, stack):
        e = c["entries"][name]
        model = ROOT / c["id"] / name / "model"
        if checkpoint(model) != e["hash"]:
            raise RuntimeError("Model changed")
        cmd = e["inference"]
        self.job = docker(
            "create",
            "-i",
            *container_args(c["profile"]),
            "-v",
            f"{model}:/model:ro",
            "--entrypoint",
            cmd[0],
            e["image"],
            *cmd[1:],
        )
        stack.callback(docker, "rm", "-f", self.job)
        self.proc, self.q = spawn(self.job)
        try:
            _, line = self.q.get(timeout=60)
        except queue.Empty:
            line = None
        self.dead = not line or line.strip() != b"READY"
        self.waiting = False
        if not self.dead:
            docker("pause", self.job)
            os.set_blocking(self.proc.stdin.fileno(), False)
        elif self.proc.poll() is None:
            docker("kill", self.job)

    def decide(self, obs, budget, s):
        if self.dead:
            return None
        if self.proc.poll() is not None:
            self.dead = True
            return None
        try:
            data = json.dumps(obs, separators=(",", ":")).encode() + b"\n"
            docker("unpause", self.job)
            start = time.monotonic()
            if not self.waiting:
                fd = self.proc.stdin.fileno()
                while data:
                    left = budget - (time.monotonic() - start)
                    if left <= 0 or not select.select([], [fd], [], left)[1]:
                        self.dead = True
                        return None
                    data = data[os.write(fd, data) :]
            end, line = self.q.get(timeout=max(0, budget - (time.monotonic() - start)))
            if not line:
                self.dead = True
                return None
            if self.waiting:
                self.waiting = False
                return None
            if not 0 <= end - start <= budget:
                return None
            msg = json.loads(line)
            if msg.pop("tick") != obs["tick"]:
                return None
            return Action(**msg).checked(s)
        except queue.Empty:
            self.waiting = True
            return None
        except (ValueError, KeyError, TypeError, AttributeError):
            return None
        except (BrokenPipeError, subprocess.CalledProcessError):
            self.dead = True
            return None
        finally:
            if self.proc.poll() is None:
                try:
                    docker("pause", self.job)
                except subprocess.CalledProcessError:
                    self.dead = True


def fight(c, index, game_type=Game, agent_type=Agent):
    f = c["fixtures"][index]
    s = c["scenarios"][f["style"]]
    seed = c["secret"][f["style"]][f["seedIndex"]]
    misses = [0, 0]
    with contextlib.ExitStack() as stack:
        game = game_type(s, seed)
        stack.callback(game.close)
        agents = [agent_type(c, name, stack) for name in f["sides"]]
        file = stack.enter_context(open(ROOT / c["id"] / f"{index}.jsonl", "w"))

        def record(t, **extras):
            file.write(
                json.dumps(
                    dict(
                        tick=t,
                        **{k: v for k, v in game.frame.items() if k != "observations"},
                        **extras,
                    ),
                    allow_nan=False,
                )
                + "\n"
            )
            file.flush()

        record(0, blocks=game.blocks)
        forfeits = []
        for t in range(s["ticks"]):
            actions = [{}, {}]
            timings = [0, 0]
            for i in [0, 1] if t % 2 == 0 else [1, 0]:
                start = time.monotonic()
                response = agents[i].decide(
                    dict(game.frame["observations"][i], tick=t, remaining=s["ticks"] - t),
                    c["deadline"] / 1000,
                    s,
                )
                timings[i] = round((time.monotonic() - start) * 1000, 2)
                if response is None:
                    misses[i] += 1
                actions[i] = response or Action().checked(s)
                if agents[i].dead or misses[i] >= c["misses"]:
                    forfeits.append(i)
            if forfeits:
                break
            game.step(actions)
            record(t + 1, actions=actions, wallMs=timings)
            if not all(game.frame["alive"]):
                break
        damage = game.frame["damage"]
        winner, reason = outcome(game.frame["alive"], damage, forfeits)
        f.update(
            damage=damage,
            winner=winner,
            reason=reason,
            misses=misses,
            forfeit=forfeits,
            ticks=t + int(not forfeits),
        )


def run(c):
    cid = c["id"]
    p = profile()
    if not (GAME / "eula.txt").is_file():
        raise RuntimeError("Minecraft EULA acceptance required before scheduling")
    if c["phase"] == "Queued":
        for e in c["entries"].values():
            if "@" in e["image"]:
                docker("pull", e["image"])
            docker("image", "inspect", "--format", "{{.Id}}", e["image"])
        c["phase"] = "Open"
        lock(c, p)
        update(cid, **{k: v for k, v in c.items() if k != "id"})
    elif c["profile"] != p:
        raise RuntimeError("Worker profile changed")
    for name, e in c["entries"].items():
        if e["status"] != "Frozen":
            if e["elapsed"] >= c["seconds"]:
                raise RuntimeError("Training budget exhausted")
            train(c, name, e)
    if p["gpu"] and os.getenv("DM_EXPERIMENTAL_GPU") != "1":
        raise RuntimeError("GPU isolation unverified. Experimental mode required")
    update(cid, phase="Finals")
    for index, f in enumerate(c["fixtures"]):
        if "winner" in f:
            continue
        update(cid, live=index)
        fight(c, index)
        update(cid, fixtures=c["fixtures"])
    update(cid, phase="Finished", live=None)


def main():
    guard = open(ROOT / "worker.lock", "w")
    fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
    for old in docker("ps", "-aq", "--filter", "label=deepmine.job=1").split():
        docker("rm", "-f", old)

    def heartbeat():
        while True:
            try:
                info = profile()
                if info["gpu"]:
                    info["telemetry"] = subprocess.check_output(
                        [
                            "nvidia-smi",
                            "-i",
                            info["gpu"],
                            "--query-gpu=utilization.gpu,memory.used,temperature.gpu",
                            "--format=csv,noheader",
                        ],
                        text=True,
                    ).strip()
            except Exception:
                info = {"status": "Check Docker and bridge installation"}
            with transaction() as d:
                d["worker"] = dict(**info, lastSeen=time.time())
            time.sleep(5)

    threading.Thread(target=heartbeat, daemon=True).start()
    while True:
        with transaction() as d:
            c = next(
                (v for v in d["cups"].values() if v["phase"] in ["Queued", "Training", "Finals"]),
                None,
            )
        if not c:
            time.sleep(2)
            continue
        try:
            run(c)
        except Exception as exc:
            traceback.print_exc()
            with transaction() as d:
                failed = d["cups"][c["id"]]
                failed.update(
                    resume=failed["phase"],
                    phase="Paused",
                    error=str(exc)[:200]
                    if isinstance(exc, RuntimeError)
                    else "Worker error. See operator logs.",
                )


if __name__ == "__main__":
    main()
