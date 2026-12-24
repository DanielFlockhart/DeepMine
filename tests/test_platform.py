import contextlib
import hashlib
import io
import json
import stat
import zipfile

import pytest
from fastapi.testclient import TestClient
from google.api_core.exceptions import NotFound

from deepmine import artifacts, cloud, hardware, store, worker
from deepmine.api import app
from deepmine.game import Game
from deepmine.rules import presets


def archive(*extra):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("train.py", "pass")
        z.writestr("compete.py", "pass")
        for name, value in extra:
            z.writestr(name, value)
    return out.getvalue()


@pytest.fixture
def console():
    a, b = (TestClient(app, headers={"x-deepmine": "1"}) for _ in range(2))
    for client, name in [(a, "admin"), (b, "guest")]:
        code = a.post("/api/invite").json() if client is b else "secret-code"
        assert client.post(
            "/api/login", json=dict(name=name, password="local-test-password", invite=code)
        ).is_success
    cid = a.post("/api/cups", json=dict(name="duel", scenarios=presets()[:1], seeds=1)).json()
    return a, b, f"/api/cups/{cid}"


def test_upload(console, tmp_path):
    a, b, url = console
    source = a.get("/api/starter.zip").content
    request = url + "/upload?agent=Python&version=v1"
    assert (
        TestClient(app, headers={"x-deepmine": "1"}).post(request, content=source).status_code
        == 401
    )
    assert a.post(request, content=b"bad").status_code == 422
    assert a.post(request, content=b"z" * (artifacts.LIMIT + 1)).status_code == 413
    digest = a.post(request, content=source).json()["sha256"]
    assert digest == hashlib.sha256(source).hexdigest()
    assert digest not in b.get("/api/state").text
    dest = tmp_path / "src"
    dest.mkdir()
    artifacts.prepare(digest, dest)
    assert "Practice" in (dest / "train.py").read_text()
    (tmp_path / "sources" / (digest + ".zip")).write_bytes(archive())
    with pytest.raises(RuntimeError, match="changed"):
        artifacts.prepare(digest, dest)
    assert b.post(request, content=source).is_success
    assert a.post(url + "/start").is_success
    assert b.post(request, content=source).status_code == 409


def test_bad_archives():
    link = zipfile.ZipInfo("model")
    link.create_system = 3
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    for item in ("../a", "/absolute", "foo/bar", "TRAIN.py", "a\\b", link):
        with pytest.raises(ValueError):
            artifacts.unpack(archive((item, "x")))
    with pytest.raises(ValueError):
        artifacts.unpack(archive(("huge", b"x" * (16 << 20))))


def test_gpu(monkeypatch):
    monkeypatch.setenv("DM_GPU", "0,1")
    monkeypatch.setattr(hardware, "query", lambda x, *a: f"GPU-{x}, T4, 15360, 555")
    profile = hardware.selection()
    for i in range(2):
        args = worker.container_args(hardware.for_side(dict(profile, cpu="0", ram="1g"), i))
        assert f"--gpus=device=GPU-{i}" in args
        assert "--network=none" in args
    with pytest.raises(RuntimeError, match="in use"):
        hardware.assert_idle(profile["devices"])
    monkeypatch.setenv("DM_GPU", "0,0")
    with pytest.raises(RuntimeError):
        hardware.selection()
    monkeypatch.setenv("DM_GPU", "0")
    assert hardware.for_side(hardware.selection(), 0)["gpu"] == ""
    monkeypatch.setenv("DM_GPU", "0,1")
    monkeypatch.setattr(hardware, "query", lambda x, *a: f"GPU-{x}, GPU model {x}, 15360, 555")
    with pytest.raises(RuntimeError):
        hardware.selection()


def test_spectator_config(monkeypatch):
    monkeypatch.delenv("DM_SPECTATORS", raising=False)
    assert Game.spectators() is None
    monkeypatch.setenv("DM_SPECTATORS", "View_1,View2")
    assert Game.spectators()["address"].startswith("127.0.0.1:")
    for name in ("blue", "Red", "@a", "Test\nops", "a,"):
        monkeypatch.setenv("DM_SPECTATORS", name)
        with pytest.raises(RuntimeError):
            Game.spectators()


class MemoryBucket:
    def __init__(self):
        self.content = {}

    def blob(self, name):
        class Blob:
            def upload_from_string(_, data, **kwargs):
                self.content[name] = data

            def download_as_bytes(_):
                if name not in self.content:
                    raise NotFound("Pending")
                return self.content[name]

            def download_to_file(_, file):
                file.write(self.content[name])

        return Blob()


def test_remote_recording(console, monkeypatch):
    a, b, url = console
    cid = url.split("/")[-1]
    memory = MemoryBucket()
    monkeypatch.setattr(artifacts, "remote", lambda: memory)
    fixture = dict(style=0, sides=["admin", "guest"], recording="test")
    with store.transaction() as d:
        d["cups"][cid].update(phase="Finals", live=0, fixtures=[fixture])
    replay = url + "/replay/0"
    assert not b.get(replay).json()["frames"]
    with contextlib.ExitStack() as stack:
        r = artifacts.Recorder(stack, cid, 0, fixture)
        for tick in range(4):
            r.append(json.dumps(dict(tick=tick)) + "\n")
            r.flush()
        r.finish()
    assert b.get(replay).json()["frames"] == [{"tick": 0}]
    assert b.get(replay + "?offset=-1").status_code == 409
    with store.transaction() as d:
        d["cups"][cid].update(phase="Finished", live=None, fixtures=[dict(fixture, winner=None)])
    assert b.get(replay + "?offset=3").json()["done"]
    assert len(a.get(replay + "?offset=-1").content.splitlines()) == 4
    digest = hashlib.sha256(b"model").hexdigest()
    memory.content[artifacts.model_key(cid, "admin", digest)] = b"model"
    assert worker.restore({"id": cid}, "admin", {"hash": digest}).read_bytes() == b"model"


def test_cloud_launch_limits(console, monkeypatch):
    a, b, url = console
    for client in (a, b):
        assert client.post(url + "/upload?agent=agent&version=v1", content=archive()).is_success
    launch = url + "/batch"
    body = dict(profile="dual-t4", minutes=15, accept_eula=True, approve_cost=True)
    assert b.post(launch, json=body).status_code == 403
    assert a.post(launch, json=body).status_code == 422
    monkeypatch.setenv("DM_BATCH_PROFILES", "cpu,dual-t4")
    monkeypatch.setenv("DM_BATCH_MAX_MINUTES", "30")
    monkeypatch.setenv("DM_BUCKET", "test")
    monkeypatch.setenv(
        "DM_WORKER_IMAGE", "europe-west2-docker.pkg.dev/test/deepmine/dashboard@sha256:" + "a" * 64
    )
    monkeypatch.setattr(store, "FIRESTORE_PROJECT", "test")
    monkeypatch.setattr(store, "firestore_transaction", local_storage)
    a.cookies.set("__session", a.cookies.get("dm"))
    sent = []
    monkeypatch.setattr(
        cloud, "submit", lambda cid, job: sent.append(cloud.specification(cid, job))
    )
    assert a.post(launch, json=dict(body, minutes=31)).status_code == 422
    assert a.post(launch, json=dict(body, accept_eula=False)).status_code == 400
    assert a.post(launch, json=dict(body, approve_cost=False)).status_code == 400
    assert a.post(launch, json=dict(body, viewers="Red")).status_code == 422
    body["viewers"] = "Spectator1"
    assert not sent
    assert a.post(launch, json=body).is_success
    assert a.post(launch, json=body).status_code == 409
    task = sent[0]["taskGroups"][0]["taskSpec"]
    assert task["maxRetryCount"] == 0 and task["maxRunDuration"] == "900s"
    assert task["environment"]["variables"]["DM_GPU"] == "0,1"
    assert task["environment"]["variables"]["DM_SPECTATORS"] == "Spectator1"
    assert sent[0]["allocationPolicy"]["instances"][0]["policy"]["accelerators"][0]["count"] == "2"
    monkeypatch.setattr(cloud, "status", lambda config: "FAILED")
    assert a.post(launch + "/status").json() == "FAILED"
    assert a.post(url + "/start").status_code == 409
    assert a.post(launch, json=body).is_success


@contextlib.contextmanager
def local_storage():
    project = store.FIRESTORE_PROJECT
    store.FIRESTORE_PROJECT = None
    try:
        with store.transaction() as d:
            store.FIRESTORE_PROJECT = project
            yield d
    finally:
        store.FIRESTORE_PROJECT = project
