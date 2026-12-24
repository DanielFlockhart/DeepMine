"""Reserve whole physical GPUs for the duration of a fixture."""

import os
import re
import subprocess


def query(device, fields, kind="gpu"):
    result = subprocess.check_output(
        ["nvidia-smi", "-i", device, f"--query-{kind}={fields}", "--format=csv,noheader,nounits"],
        text=True,
        timeout=10,
    )
    return result.strip()


def assert_idle(devices):
    for device in devices:
        if query(device, "pid", "compute-apps"):
            raise RuntimeError("A selected GPU is already in use")
        if query(device, "mig.mode.current").lower() not in ("disabled", "[n/a]", "n/a"):
            raise RuntimeError("Use a whole GPU with MIG disabled")


def selection():
    raw = os.getenv("DM_GPU", "")
    if not raw:
        return dict(gpu="", devices=[], device="CPU")
    selectors = raw.split(",")
    if len(selectors) not in (1, 2):
        raise RuntimeError("Select one GPU for training or two for dedicated finals")
    devices = []
    spec = None
    for selector in selectors:
        if not re.fullmatch(r"\d+|GPU-[0-9a-fA-F-]+", selector):
            raise RuntimeError("Use physical NVIDIA device indices or UUIDs")
        uid, model = query(selector, "uuid,name,memory.total,driver_version").split(",", 1)
        if not uid.startswith("GPU-") or uid in devices or (spec and spec != model):
            raise RuntimeError("Finals require two distinct GPUs of the same type, VRAM and driver")
        devices.append(uid)
        spec = model
    return dict(
        gpu=devices[0],
        device=spec.strip(),
        devices=devices,
        finals="Dedicated GPU per side" if len(devices) == 2 else "CPU only",
    )


def for_side(profile, side):
    devices = profile.get("devices", [])
    return {**profile, "gpu": devices[side] if len(devices) == 2 else ""}
