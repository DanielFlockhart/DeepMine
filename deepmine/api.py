import asyncio
import hashlib
import hmac
import io
import json
import os
import secrets
import time
import zipfile
from pathlib import Path
from typing import Annotated

from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import Field, StrictBool, StringConstraints
from starlette.concurrency import run_in_threadpool

from . import artifacts, cloud, lobby, store, tour
from .protocol import MIGRATION, PROTOCOL
from .rules import Cup, Name, Scenario, Strict, presets, standings

app = FastAPI(title="DeepMine")

if os.getenv("K_SERVICE"):
    if not store.FIRESTORE_PROJECT or store.URL or os.getenv("FIRESTORE_EMULATOR_HOST"):
        raise RuntimeError("Cloud Run requires DM_FIRESTORE_PROJECT and a live Firestore database")
    if len(os.getenv("DM_ADMIN_CODE", "").strip()) < 32:
        raise RuntimeError("Configure a fresh DM_ADMIN_CODE in Secret Manager")
    os.environ["DM_HTTPS"] = "1"
    # Verify access before Cloud Run sends traffic to this revision.
    with store.transaction():
        pass


@app.exception_handler(store.StateConflict)
async def conflict(req, exc):
    return JSONResponse({"detail": "Data changed. Refresh and try again."}, 409)


@app.exception_handler(store.StateFull)
async def full(req, exc):
    return JSONResponse({"detail": "Console storage limit reached."}, 507)


def key(s):
    return hashlib.sha256(s.encode()).hexdigest()


def password(s, salt):
    return hashlib.scrypt(s.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex()


def session_cookie():
    # Firebase Hosting forwards only __session to a Cloud Run rewrite.
    return "__session" if store.FIRESTORE_PROJECT else "dm"


def identity(req, d):
    session = d["sessions"].get(key(req.cookies.get(session_cookie(), "")))
    if not session or session[1] < time.time():
        raise HTTPException(401, "Please sign in")
    return session[0]


def user(req: Request):
    if not req.cookies.get(session_cookie()):
        raise HTTPException(401, "Please sign in")
    with store.transaction() as d:
        return identity(req, d)


def admin(name=Depends(user)):
    with store.transaction() as d:
        if not d["users"][name]["admin"]:
            raise HTTPException(403, "Administrator only")
    return name


@app.middleware("http")
async def protect(req, call_next):
    if req.method != "GET" and req.headers.get("x-deepmine") != "1":
        return JSONResponse({"detail": "Missing client header"}, 403)
    r = await call_next(req)
    r.headers["cache-control"] = "no-store"
    return r


class Login(Strict):
    name: Annotated[str, StringConstraints(pattern="^[A-Za-z0-9_-]{2,32}$")]
    password: str = Field(min_length=10, max_length=256)
    invite: str = ""


@app.post("/api/login")
def login(data: Login, res: Response):
    with store.transaction() as d:
        u = d["users"].get(data.name)
        if not u:
            first = not d["users"]
            if first:
                if not data.invite or not hmac.compare_digest(
                    key(data.invite), key(os.getenv("DM_ADMIN_CODE", ""))
                ):
                    raise HTTPException(403, "Enter the bootstrap code")
            elif key(data.invite) in d["invites"]:
                d["invites"].remove(key(data.invite))
            else:
                raise HTTPException(403, "A valid invitation is required")
            salt = secrets.token_hex(16)
            u = d["users"][data.name] = dict(
                salt=salt, hash=password(data.password, salt), admin=first
            )
        elif not hmac.compare_digest(u["hash"], password(data.password, u["salt"])):
            raise HTTPException(403, "Invalid credentials")
        token = secrets.token_urlsafe()
        d["sessions"] = {k: v for k, v in d["sessions"].items() if v[1] > time.time()}
        d["sessions"][key(token)] = [data.name, time.time() + 86400]
        res.set_cookie(
            session_cookie(),
            token,
            httponly=True,
            samesite="strict",
            secure=os.getenv("DM_HTTPS") == "1",
            max_age=86400,
        )
        return data.name


@app.post("/api/logout")
def logout(req: Request, res: Response):
    with store.transaction() as d:
        d["sessions"].pop(key(req.cookies.get(session_cookie(), "")), None)
    res.delete_cookie(
        session_cookie(), secure=os.getenv("DM_HTTPS") == "1", httponly=True, samesite="strict"
    )


@app.post("/api/invite")
def invite(_=Depends(admin)):
    code = secrets.token_urlsafe(16)
    with store.transaction() as d:
        d["invites"].append(key(code))
    return code


def cup(d, cid):
    if cid not in d["cups"]:
        raise HTTPException(404, "Competition not found")
    return d["cups"][cid]


def view(req):
    if not req.cookies.get(session_cookie()):
        raise HTTPException(401, "Please sign in")
    with store.transaction() as d:
        name = identity(req, d)
        raw = json.loads(json.dumps(d["cups"]))
        is_admin = d["users"][name]["admin"]
        for c in raw.values():
            c.pop("relay", None)
            if c["phase"] != "Finished":
                c.pop("secret", None)
            if not is_admin:
                c.get("cloud", {}).pop("viewers", None)
                c.pop("tunnel", None)
            c["standings"] = standings(c)
            for owner, e in c["entries"].items():
                if owner != name:
                    c["entries"][owner] = {
                        k: e[k]
                        for k in ["name", "version", "status", "hash", "image"]
                        if k in e and (k != "image" or is_admin)
                    }
        return dict(
            user=name,
            admin=is_admin,
            cups=raw,
            worker=d["worker"],
            pollSeconds=(
                3
                if any(c["phase"] in ("Queued", "Training", "Finals") for c in raw.values())
                else 30
            )
            if store.FIRESTORE_PROJECT
            else 0,
            lobby=lobby.host(),
            uploads=artifacts.available(),
            cloud=cloud.options() if is_admin else {},
            batchMinutes=cloud.limit() if is_admin else 0,
            scenarios=presets() + d["scenarios"],
        )


@app.get("/api/state")
def state(req: Request):
    return view(req)


@app.websocket("/api/events")
async def events(ws: WebSocket):
    if store.FIRESTORE_PROJECT:
        await ws.close()
        return
    await ws.accept()
    last = None
    try:
        while True:
            data = await run_in_threadpool(view, ws)
            if data != last:
                await ws.send_json(data)
            last = data
            await asyncio.sleep(1)
    except WebSocketDisconnect:
        return
    except Exception:
        await ws.close()


@app.post("/api/scenarios")
def save(s: Scenario, _=Depends(admin)):
    with store.transaction() as d:
        d["scenarios"].append(s.model_dump())


@app.post("/api/cups")
def create(c: Cup, _=Depends(admin)):
    cid = secrets.token_hex(6)
    with store.transaction() as d:
        d["cups"][cid] = dict(**c.model_dump(), phase="Open", entries={}, fixtures=[], id=cid)
    return cid


Command = Annotated[
    list[Annotated[str, StringConstraints(min_length=1, max_length=512)]],
    Field(min_length=1, max_length=64),
]


class Entry(Strict):
    name: Name
    version: Name
    image: Annotated[
        str, StringConstraints(pattern=r"^([a-z0-9][a-z0-9./:_-]*@)?sha256:[0-9a-f]{64}$")
    ]
    training: Command
    inference: Command
    protocol: str = Field(PROTOCOL, pattern=f"^{PROTOCOL}$")


@app.post("/api/cups/{cid}/entry")
def submit(cid: str, e: Entry, name=Depends(user)):
    register(cid, name, e.model_dump())


def register(cid, name, fields):
    with store.transaction() as d:
        c = cup(d, cid)
        if c["phase"] != "Open":
            raise HTTPException(409, "Entries locked")
        c["entries"][name] = dict(**fields, status="Submitted", elapsed=0, logs=[], metrics=[])


@app.get("/api/starter.zip")
def starter(_=Depends(user)):
    stream = io.BytesIO()
    base = Path(__file__).resolve().parent.parent / "example"
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as z:
        for source, name in [
            ("sdk.py", "sdk.py"),
            ("practice_train.py", "train.py"),
            ("compete.py", "compete.py"),
        ]:
            z.write(base / source, name)
    return Response(
        stream.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=deepmine-starter.zip"},
    )


@app.post("/api/cups/{cid}/upload")
async def upload(cid: str, req: Request, agent: Name, version: Name, name=Depends(user)):
    if not artifacts.available():
        raise HTTPException(503, "Configure shared storage before uploading")

    def check():
        with store.transaction() as d:
            if cup(d, cid)["phase"] != "Open":
                raise HTTPException(409, "Entries locked")

    await run_in_threadpool(check)
    data = bytearray()
    async for chunk in req.stream():
        if len(data) + len(chunk) > artifacts.LIMIT:
            raise HTTPException(413, "ZIP exceeds 8 MiB")
        data.extend(chunk)
    try:
        digest = await run_in_threadpool(artifacts.save_source, bytes(data))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    fields = dict(
        name=agent,
        version=version,
        archive=digest,
        protocol=PROTOCOL,
        training=["python", "-u", "train.py"],
        inference=["python", "-u", "compete.py"],
    )
    await run_in_threadpool(register, cid, name, fields)
    return {"sha256": digest}


@app.post("/api/cups/{cid}/start")
def start(cid: str, _=Depends(admin)):
    with store.transaction() as d:
        c = cup(d, cid)
        if c.get("cloud"):
            raise HTTPException(409, "Resume via Google Batch")
        if c.get("listed"):
            raise HTTPException(409, "Unlist the competition or use Google Batch")
        queue(c)


def queue(c):
    if any(e.get("protocol") != PROTOCOL for e in c["entries"].values()):
        raise HTTPException(409, MIGRATION)
    if c["phase"] == "Paused":
        c["phase"] = c.pop("resume")
        c.pop("error", None)
    elif c["phase"] == "Open" and len(c["entries"]) >= 2:
        c["phase"] = "Queued"
    else:
        raise HTTPException(
            409, "Need an open competition with at least two entrants or a paused run"
        )


@app.get("/api/lobby/directory")
def lobby_directory(req: Request):
    lobby.authorize(req.headers.get("x-deepmine-lobby", ""))
    with store.transaction() as d:
        return lobby.directory(d["cups"])


class Listing(Strict):
    listed: StrictBool


@app.post("/api/cups/{cid}/listing")
def listing(cid: str, data: Listing, _=Depends(admin)):
    if not lobby.host():
        raise HTTPException(409, "Configure the lobby first")
    with store.transaction() as d:
        c = cup(d, cid)
        if c["phase"] != "Open":
            raise HTTPException(409, "Listings lock when queued")
        c["listed"] = data.listed


class Launch(Strict):
    profile: str
    minutes: int = Field(ge=1, le=1440)
    accept_eula: StrictBool
    approve_cost: StrictBool
    viewers: str = Field("", max_length=255)


@app.post("/api/cups/{cid}/batch")
def launch(cid: str, data: Launch, _=Depends(admin)):
    if data.accept_eula is not True or data.approve_cost is not True:
        raise HTTPException(400, "Minecraft EULA and cloud charges require approval")
    with store.transaction() as d:
        c = cup(d, cid)
        if any(
            other.get("cloud") and other["phase"] in ("Queued", "Training", "Finals")
            for other in d["cups"].values()
        ):
            raise HTTPException(409, "A Batch competition is already active")
        if c["phase"] == "Paused" and not c.get("cloud"):
            raise HTTPException(409, "Resume on the original local worker")
        queue(c)
        try:
            cloud.reserve(c, data.profile, data.minutes, data.viewers)
            c.pop("tunnel", None)
            c.pop("relay", None)
            config = c["cloud"]
            cloud.specification(cid, config)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    # Persist the unique assignment before submission. An ambiguous timeout
    # must never trigger a second paid job.
    try:
        cloud.submit(cid, config)
    except Exception as exc:
        raise HTTPException(
            502, "Batch submission unconfirmed. Check job status before retrying."
        ) from exc
    return config["job"]


@app.post("/api/cups/{cid}/batch/status")
def reconcile(cid: str, _=Depends(admin)):
    with store.transaction() as d:
        config = cup(d, cid).get("cloud")
        if not config:
            raise HTTPException(404, "No Batch job")
    try:
        status = cloud.status(config)
    except Exception as exc:
        raise HTTPException(502, "Batch status unavailable") from exc
    if status in ("FAILED", "SUCCEEDED", "DELETED", "MISSING", "CANCELLED"):
        with store.transaction() as d:
            c = cup(d, cid)
            if c.get("cloud") == config and c["phase"] in ("Queued", "Training", "Finals"):
                c.update(
                    resume=c["phase"],
                    phase="Paused",
                    spectator=None,
                    error="Batch job ended early. Check the job logs before resuming.",
                )
    return status


@app.get("/api/cups/{cid}/replay/{index}")
def replay(cid: str, index: int, offset: int = 0, _=Depends(user)):
    with store.transaction() as d:
        c = cup(d, cid)
        if index < 0 or index >= len(c["fixtures"]):
            raise HTTPException(404)
        fixture = c["fixtures"][index]
        finished = "winner" in fixture
        active = c["phase"] == "Finals" and c.get("live") == index
    if "recording" in fixture and artifacts.remote() is not None:
        parts = fixture.get("parts")
        if offset < 0:
            if parts is None:
                raise HTTPException(409, "Wait until this match finishes to download it")

            def stream():
                for n in range(parts):
                    body = artifacts.read_part(cid, index, fixture, n)
                    if body is None:
                        raise RuntimeError("Recording incomplete")
                    yield body

            return StreamingResponse(
                stream(),
                media_type="application/x-ndjson",
                headers={"Content-Disposition": f"attachment; filename={cid}-{index}.jsonl"},
            )
        if parts is not None and offset >= parts:
            return dict(frames=[], offset=offset, done=True)
        data = artifacts.read_part(cid, index, fixture, offset)
        if data is None:
            if not active:
                raise HTTPException(404, "Recording unavailable")
            return dict(frames=[], offset=offset, done=False)
        return dict(
            frames=[json.loads(line) for line in data.splitlines()],
            offset=offset + 1,
            done=parts == offset + 1,
        )
    path = store.ROOT / cid / f"{index}.jsonl"
    if not path.exists():
        raise HTTPException(404, "Recording unavailable")
    if offset < 0:
        return FileResponse(path, filename=f"{cid}-{index}.jsonl")
    with path.open("rb") as f:
        if offset > path.stat().st_size:
            offset = 0
        f.seek(offset)
        lines = []
        while len(lines) < 200:
            pos = f.tell()
            line = f.readline()
            if not line.endswith(b"\n"):
                break
            lines.append(json.loads(line))
        return dict(
            frames=lines,
            offset=f.tell() if len(lines) == 200 else pos,
            done=finished and len(lines) < 200,
        )


@app.get("/api/catalog")
def catalog(_=Depends(user)):
    path = store.ROOT / "catalog.json"
    if path.is_file():
        return FileResponse(path)
    return sorted({item["id"] for s in presets() for item in s["inventory"].values()})


@app.get("/api/tour")
def preview():
    return tour.state()


@app.get("/api/tour/{index}")
def preview_match(index: int):
    if not 0 <= index < 6:
        raise HTTPException(404)
    return tour.replay(index)


@app.post("/api/preview")
def preview_map(s: Scenario, normalize: bool = False):
    from .game import terrain

    if normalize:
        # YAML imports can omit fields. Use the same defaults as a saved scenario.
        return s.model_dump()
    return terrain(s.model_dump(), 314)


if os.getenv("DM_STATIC"):
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=os.environ["DM_STATIC"], html=True))
