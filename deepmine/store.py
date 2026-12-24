"""Competition state in SQLite, PostgreSQL, or a versioned Firestore document."""

import json
import os
import sqlite3
import zlib
from contextlib import contextmanager
from functools import cache
from pathlib import Path

ROOT = Path(os.getenv("DM_DATA", ".local/data")).resolve()
ROOT.mkdir(parents=True, exist_ok=True)
URL = os.getenv("DATABASE_URL")
FIRESTORE_PROJECT = os.getenv("DM_FIRESTORE_PROJECT")


class StateConflict(Exception):
    pass


class StateFull(Exception):
    pass


def empty_state():
    return dict(users={}, sessions={}, invites=[], cups={}, scenarios=[], worker={})


@cache
def firestore_client(project):
    from google.cloud import firestore

    return firestore.Client(project=project)


@contextmanager
def firestore_transaction():
    from google.api_core.exceptions import Conflict, FailedPrecondition, NotFound

    client = firestore_client(FIRESTORE_PROJECT)
    doc = client.document("deepmine/console")
    snapshot = doc.get()
    initial = zlib.decompress(snapshot.get("body")).decode() if snapshot.exists else None
    data = json.loads(initial) if initial is not None else empty_state()
    yield data
    value = json.dumps(data, allow_nan=False, separators=(",", ":"))
    if value == initial or (initial is None and data == empty_state()):
        return
    payload = zlib.compress(value.encode())
    if len(payload) > 1_000_000:
        raise StateFull
    # Concurrent requests (including two bootstrap attempts) must never
    # silently replace a newer snapshot or recreate a deleted document.
    try:
        if snapshot.exists:
            option = client.write_option(last_update_time=snapshot.update_time)
            doc.update({"body": payload}, option=option)
        else:
            doc.create({"body": payload})
    except (Conflict, FailedPrecondition, NotFound) as exc:
        raise StateConflict from exc


@contextmanager
def transaction():
    if FIRESTORE_PROJECT:
        with firestore_transaction() as data:
            yield data
        return
    if URL:
        import psycopg

        db = psycopg.connect(URL)
    else:
        db = sqlite3.connect(ROOT / "state.db", timeout=20)
    try:
        if not URL:
            db.execute("BEGIN IMMEDIATE")
        else:
            db.execute("SELECT pg_advisory_xact_lock(804901)")
        db.execute("CREATE TABLE IF NOT EXISTS state (id integer PRIMARY KEY, body text)")
        row = db.execute("SELECT body FROM state WHERE id=1").fetchone()
        initial = row[0] if row else "{}"
        obj = json.loads(initial) if row else empty_state()
        yield obj
        value = json.dumps(obj, allow_nan=False)
        if value != initial:
            param = "%s" if URL else "?"
            db.execute(
                f"INSERT INTO state VALUES(1,{param}) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
                (value,),
            )
        db.commit()
    finally:
        db.close()
