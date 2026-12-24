"""Launch a bounded, one-competition Google Batch job. Never execute submissions in the API."""

import os
import re
import secrets
import time
from functools import cache
from pathlib import Path

from . import lobby, store

MACHINES = {
    "cpu": ("e2-standard-4", 0),
    "t4": ("n1-standard-4", 1),
    "dual-t4": ("n1-standard-8", 2),
}


def options():
    allowed = os.getenv("DM_BATCH_PROFILES", "").split(",")
    if not (store.FIRESTORE_PROJECT and os.getenv("DM_BUCKET") and os.getenv("DM_WORKER_IMAGE")):
        return {}
    return {k: v[0] for k, v in MACHINES.items() if k in allowed}


def limit():
    return min(24 * 60, max(1, int(os.getenv("DM_BATCH_MAX_MINUTES", "60"))))


def region():
    return os.getenv("DM_BATCH_REGION", "europe-west2")


def reserve(c, profile, minutes, viewers=""):
    if profile not in options() or not 1 <= minutes <= limit():
        raise ValueError("Cloud profile disabled or time limit exceeded")
    if c.get("cloud") and c["cloud"]["profile"] != profile:
        raise ValueError("Resume on the same hardware profile")
    for entry in c["entries"].values():
        if "archive" not in entry:
            image = entry["image"]
            if "@" not in image or image.split("/")[0] not in ("ghcr.io", "docker.io"):
                raise ValueError("Batch requires a ZIP or public docker.io or ghcr.io image digest")
    if viewers and any(
        not re.fullmatch("[A-Za-z0-9_]{1,16}", name) or name.lower() in ("red", "blue")
        for name in viewers.split(",")
    ):
        raise ValueError("Use comma-separated Minecraft names. Red and Blue are reserved.")
    if c.get("listed"):
        lobby.validate_viewers(viewers)
    job = f"dm-{c['id']}-{secrets.token_hex(4)}"
    c["cloud"] = dict(
        job=job,
        lobby=bool(c.get("listed")),
        viewers=viewers,
        profile=profile,
        minutes=minutes,
        started=time.time(),
        image=c.get("cloud", {}).get("image", os.environ["DM_WORKER_IMAGE"]),
    )


def specification(cid, config):
    machine, count = MACHINES[config["profile"]]
    project = store.FIRESTORE_PROJECT
    address = f"deepmine-worker@{project}.iam.gserviceaccount.com"
    image = config["image"]
    if not re.fullmatch(
        re.escape(f"{region()}-docker.pkg.dev/{project}/deepmine/dashboard@sha256:")
        + "[0-9a-f]{64}",
        image,
    ):
        raise ValueError("Invalid supervisor image")
    policy = dict(machineType=machine, bootDisk=dict(sizeGb="60", type="pd-balanced"))
    if count:
        policy["accelerators"] = [dict(type="nvidia-tesla-t4", count=str(count))]
    env = dict(
        DM_FIRESTORE_PROJECT=project,
        DM_BUCKET=os.environ["DM_BUCKET"],
        DM_CUP_ID=cid,
        DM_JOB_ID=config["job"],
        DM_SPECTATORS=config.get("viewers", ""),
        DM_AGENT_IMAGE=image,
        DM_GPU=",".join(map(str, range(count))),
    )
    task = dict(
        runnables=[{"script": {"text": Path(__file__).with_name("batch.sh").read_text()}}],
        environment={"variables": env},
        computeResource=dict(cpuMilli=4000, memoryMib=13000),
        maxRetryCount=0,
        maxRunDuration=f"{config['minutes'] * 60}s",
    )
    network = {}
    if config.get("lobby"):
        lobby.validate_viewers(config["viewers"])
        env["DM_LOBBY_IP"] = lobby.host()
        network = dict(
            networkInterfaces=[
                dict(
                    network=f"projects/{project}/global/networks/{lobby.NETWORK}",
                    subnetwork=f"projects/{project}/regions/{region()}/subnetworks/{lobby.NETWORK}",
                )
            ]
        )
    return dict(
        taskGroups=[dict(taskCount="1", parallelism="1", taskSpec=task)],
        allocationPolicy=dict(
            instances=[dict(policy=policy, installGpuDrivers=bool(count))],
            serviceAccount={"email": address},
            **({"network": network} if network else {}),
        ),
        labels={"competition": cid},
        logsPolicy={"destination": "CLOUD_LOGGING"},
    )


@cache
def client():
    import google.auth
    from google.auth.transport.requests import AuthorizedSession

    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    return AuthorizedSession(creds)


def endpoint():
    return f"https://batch.googleapis.com/v1/projects/{store.FIRESTORE_PROJECT}/locations/{region()}/jobs"


def submit(cid, config):
    response = client().post(
        endpoint(), params={"jobId": config["job"]}, json=specification(cid, config), timeout=15
    )
    response.raise_for_status()


def status(config):
    response = client().get(endpoint() + "/" + config["job"], timeout=10)
    if response.status_code == 404 and time.time() - config["started"] > 180:
        return "MISSING"
    response.raise_for_status()
    return response.json()["status"]["state"]
