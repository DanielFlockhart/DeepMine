"""Single-host transactional state. PostgreSQL in Compose, SQLite for development."""

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(os.getenv("DM_DATA", ".local/data")).resolve()
ROOT.mkdir(parents=True, exist_ok=True)
URL = os.getenv("DATABASE_URL")


@contextmanager
def transaction():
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
        obj = (
            json.loads(initial)
            if row
            else dict(users={}, sessions={}, invites=[], cups={}, scenarios=[], worker={})
        )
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
