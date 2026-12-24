"""Serial, single-machine worker. Never put the Docker socket inside the API."""

import contextlib
import fcntl
import hashlib
import json
import math
import os
import platform
import queue
import secrets
import select
import subprocess
import tempfile
import threading
import time
import traceback
from pathlib import Path

from . import artifacts, hardware, lobby, store
from .game import GAME, Game, practice
from .protocol import MIGRATION, PROTOCOL, Action, player_view
from .rules import lock, outcome
from .store import ROOT, transaction


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=120).strip()


def profile():
    return dict(
        **hardware.selection(),
        cpu=os.getenv("DM_CORES", "0-1"),
        ram=os.getenv("DM_RAM", "4g"),
        machine=platform.node(),
        minecraft="26.4.1",
        loader="0.20.1",
        carpet="26.4.1",
        protocol=PROTOCOL,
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
        "--env=NVIDIA_VISIBLE_DEVICES=" + (p["gpu"] or "void"),
        "--env=NVIDIA_DRIVER_CAPABILITIES=compute,utility",
    ] + (["--gpus=device=" + p["gpu"]] if p["gpu"] else [])


def mutate(cid, write):
    for attempt in range(8):
        try:
            with transaction() as d:
                write(d["cups"][cid])
            return
        except store.StateConflict:
            time.sleep(0.05 * (attempt + 1))
    raise RuntimeError("Console is busy. Resume the competition.")


def update(cid, **fields):
    mutate(cid, lambda cup: cup.update(fields))


def source_args(e, stack):
    if "archive" not in e:
        return []
    folder = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=ROOT)))
    artifacts.prepare(e["archive"], folder)
    return ["-v", f"{folder}:/agent:ro", "--workdir=/agent", "-e", "PYTHONDONTWRITEBYTECODE=1"]


def restore(c, name, e):
    model = ROOT / c["id"] / name / "model"
    b = artifacts.remote()
    if not model.exists() and b is not None:
        model.parent.mkdir(parents=True, exist_ok=True)
        key = artifacts.model_key(c["id"], name, e["hash"])
        with tempfile.NamedTemporaryFile(dir=model.parent, delete=False) as tmp:
            b.blob(key).download_to_file(tmp)
        path = Path(tmp.name)
        path.chmod(0o444)
        if checkpoint(path) != e["hash"]:
            raise RuntimeError("Model changed in storage")
        path.replace(model)
    return model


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
        mutate(c["id"], lambda cup: cup["entries"].update({name: e}))

    with contextlib.ExitStack() as stack, tempfile.TemporaryDirectory(dir=ROOT) as temp:
        folder = Path(temp)
        folder.chmod(0o755)
        (folder / "scenarios.json").write_text(json.dumps([s["name"] for s in c["scenarios"]]))
        (folder / "scenarios.json").chmod(0o444)
        cmd = e["training"]
        job = docker(
            "create",
            "-i",
            *container_args(c["profile"]),
            *source_args(e, stack),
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

                def expire():
                    if proc.poll() is None:
                        with contextlib.suppress(subprocess.CalledProcessError):
                            docker("kill", job)

                timer = threading.Timer(
                    max(0, c["seconds"] - prior - time.monotonic() + start), expire
                )
                timer.start()
                try:
                    while True:
                        elapsed = prior + time.monotonic() - start
                        if elapsed >= c["seconds"]:
                            break
                        try:
                            _, line = q.get(timeout=min(0.5, c["seconds"] - elapsed))
                            if not line:
                                if (
                                    proc.wait(timeout=3)
                                    and time.monotonic() - start + prior < c["seconds"]
                                ):
                                    raise RuntimeError("Training failed")
                                break
                            text = line.decode(errors="replace").strip()
                            if text.startswith("DM_METRIC "):
                                data = json.loads(text[10:])
                                if (
                                    not isinstance(data, dict)
                                    or len(data) > 32
                                    or any(len(k) > 64 for k in data)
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
                    timer.cancel()
                    expire()
                    timer.join()
                    proc.wait(timeout=10)
                    save()
        finally:
            docker("rm", "-f", job)
    enforce_quota(base)
    digest = checkpoint(base / "model")
    b = artifacts.remote()
    if b is not None:
        from google.api_core.exceptions import PreconditionFailed

        key = artifacts.model_key(c["id"], name, digest)
        with contextlib.suppress(PreconditionFailed):
            b.blob(key).upload_from_filename(str(base / "model"), if_generation_match=0)
    e.update(status="Frozen", hash=digest)
    save()


class Agent:
    def __init__(self, c, name, stack):
        e = c["entries"][name]
        model = restore(c, name, e)
        if checkpoint(model) != e["hash"]:
            raise RuntimeError("Model changed")
        cmd = e["inference"]
        self.job = docker(
            "create",
            "-i",
            *container_args(c["profile"]),
            *source_args(e, stack),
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

    def decide(self, obs, budget):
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
            return Action.model_validate(json.loads(line)).checked(obs["screen"])
        except queue.Empty:
            self.waiting = True
            return None
        except (ValueError, TypeError, RecursionError):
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
        (ROOT / c["id"]).mkdir(parents=True, exist_ok=True)
        spectators = Game.spectators() if game_type is Game else None
        if spectators:
            if c.get("cloud", {}).get("lobby"):
                update(
                    c["id"],
                    spectator=dict(address=lobby.host(), wait=spectators["wait"], lobby=True),
                    relay=dict(
                        ip=lobby.arena_ip(os.environ["DM_ARENA_IP"]), round=index, seen=time.time()
                    ),
                )
            else:
                update(c["id"], spectator=spectators)
        game = game_type(s, seed, spectators) if spectators else game_type(s, seed)
        stack.callback(game.close)
        hardware.assert_idle(c.get("profile", {}).get("devices", []))
        agents = [
            agent_type({**c, "profile": hardware.for_side(c.get("profile", {}), i)}, name, stack)
            for i, name in enumerate(f["sides"])
        ]
        recorder = artifacts.Recorder(stack, c["id"], index, f)
        file = stack.enter_context(open(ROOT / c["id"] / f"{index}.jsonl", "w"))

        def record(t, **extras):
            line = (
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
            file.write(line)
            file.flush()
            recorder.append(line)

        record(0, blocks=game.blocks)
        forfeits = []
        for t in range(s["ticks"]):
            actions = [{}, {}]
            timings = [0, 0]
            for i in [0, 1] if t % 2 == 0 else [1, 0]:
                start = time.monotonic()
                response = agents[i].decide(player_view(game.frame, i), c["deadline"] / 1000)
                timings[i] = round((time.monotonic() - start) * 1000, 2)
                if response is None:
                    misses[i] += 1
                actions[i] = response or Action().checked()
                if agents[i].dead or misses[i] >= c["misses"]:
                    forfeits.append(i)
            if forfeits:
                break
            game.step(actions)
            record(t + 1, actions=actions, wallMs=timings)
            if not all(game.frame["alive"]):
                break
        if spectators and c.get("cloud", {}).get("lobby"):
            game.return_viewers()
        recorder.finish()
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
    if any(e.get("protocol") != PROTOCOL for e in c["entries"].values()):
        raise RuntimeError(MIGRATION)
    cid = c["id"]
    p = profile()
    if c.get("cloud") and os.getenv("DM_SPECTATORS") and os.getenv("DM_INSTANCE"):
        update(
            cid,
            tunnel=(
                f"gcloud compute ssh {os.environ['DM_INSTANCE']} --zone={os.environ['DM_ZONE']} "
                f"--project={store.FIRESTORE_PROJECT} --tunnel-through-iap -- -N -L 25565:127.0.0.1:25565"
            ),
        )
    if not (GAME / "eula.txt").is_file():
        raise RuntimeError("Minecraft EULA acceptance required before scheduling")
    if any("archive" in e for e in c["entries"].values()):
        runtime = os.environ.get("DM_AGENT_IMAGE", "deepmine-dashboard")
        p["runner"] = docker("image", "inspect", "--format", "{{.Id}}", runtime)
        for e in c["entries"].values():
            if "archive" in e:
                e["image"] = p["runner"]
    if c["phase"] == "Queued":
        for e in c["entries"].values():
            if "@" in e["image"]:
                if e["image"].startswith("-"):
                    raise RuntimeError("Invalid image repository")
                if c.get("cloud") and e["image"].split("/")[0] not in (
                    "ghcr.io",
                    "docker.io",
                    "registry-1.docker.io",
                ):
                    raise RuntimeError("Use a public docker.io or ghcr.io digest on Batch")
                docker("pull", e["image"])
            docker("image", "inspect", "--format", "{{.Id}}", e["image"])
        c["phase"] = "Open"
        lock(c, p)
        update(cid, **{k: v for k, v in c.items() if k != "id"})
    else:
        previous = c["profile"]
        if c.get("cloud"):
            for key in ("machine", "devices", "gpu"):
                previous[key] = p[key]
        if previous != p:
            raise RuntimeError("Worker profile changed")
        update(cid, profile=p)
        for e in c["entries"].values():
            if "@" in e["image"]:
                docker("pull", e["image"])
    for name, e in c["entries"].items():
        if e["status"] != "Frozen":
            if e["elapsed"] >= c["seconds"]:
                raise RuntimeError("Training budget exhausted")
            hardware.assert_idle(p.get("devices", []))
            train(c, name, e)
    update(cid, phase="Finals")
    for index, f in enumerate(c["fixtures"]):
        if "winner" in f:
            continue
        f["recording"] = secrets.token_hex(8)
        update(cid, live=index, fixtures=c["fixtures"], spectator=None)
        fight(c, index)
        update(cid, fixtures=c["fixtures"], relay=None, spectator=None)
    update(cid, phase="Finished", live=None, spectator=None)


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
            with contextlib.suppress(store.StateConflict):
                with transaction() as d:
                    d["worker"] = dict(**info, lastSeen=time.time())
                    if target:
                        active = d["cups"].get(target, {})
                        if active.get("relay") and active.get("cloud", {}).get("job") == job:
                            active["relay"]["seen"] = time.time()
            time.sleep(5)

    target = os.getenv("DM_CUP_ID")
    job = os.getenv("DM_JOB_ID")
    threading.Thread(target=heartbeat, daemon=True).start()
    while True:
        with transaction() as d:
            c = next(
                (
                    v
                    for v in d["cups"].values()
                    if v["phase"] in ["Queued", "Training", "Finals"]
                    and (
                        v["id"] == target and job and v.get("cloud", {}).get("job") == job
                        if target
                        else not v.get("cloud")
                    )
                ),
                None,
            )
        if not c:
            if target:
                raise RuntimeError("Cloud job no longer scheduled")
            time.sleep(2)
            continue
        try:
            run(c)
        except Exception as exc:
            traceback.print_exc()

            def pause(failed, error=exc):
                failed.update(
                    resume=failed["phase"],
                    phase="Paused",
                    spectator=None,
                    error=str(error)[:200]
                    if isinstance(error, RuntimeError)
                    else "Worker error. See operator logs.",
                )

            mutate(c["id"], pause)
            if target:
                raise
        if target:
            return


if __name__ == "__main__":
    main()
