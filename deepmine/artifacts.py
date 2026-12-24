"""Private, immutable uploads and cross-machine match artifacts."""

import gzip
import hashlib
import io
import os
import re
import stat
import struct
import tempfile
import time
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

from . import store

LIMIT = 8 << 20


@cache
def bucket(name):
    from google.cloud import storage

    return storage.Client(project=store.FIRESTORE_PROJECT).bucket(name)


def remote():
    name = os.getenv("DM_BUCKET")
    return bucket(name) if name else None


def available():
    return bool(os.getenv("DM_BUCKET") or not store.FIRESTORE_PROJECT)


def unpack(data, dest=None):
    """Check before storage and again at use. Never trust archive paths or file modes."""
    if len(data) > LIMIT:
        raise ValueError("ZIP exceeds 8 MiB")
    try:
        # Bound central-directory allocation before ZipFile builds its index.
        if len(data) < 22 or data[-22:-18] != b"PK\x05\x06" or data[-2:] != b"\0\0":
            raise ValueError("Expected a ZIP without an archive comment")
        count, size = struct.unpack_from("<HI", data, len(data) - 12)
        if count > 64 or size > 65536:
            raise ValueError("ZIP has too many files or too much metadata")
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            seen = set()
            remaining = 16 << 20
            if len(z.infolist()) != count:
                raise ValueError("Invalid ZIP index")
            for info in z.infolist():
                name = info.orig_filename
                if (
                    not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,99}", name)
                    or name.lower() in seen
                    or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG)
                    or info.flag_bits & 1
                    or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                ):
                    raise ValueError("Use unique, regular files at the top level of the ZIP")
                seen.add(name.lower())
                remaining -= info.file_size
                if remaining < 0:
                    raise ValueError("Expanded files exceed 16 MiB")
                body = z.read(info)
                if len(body) != info.file_size:
                    raise ValueError("Truncated file")
                if dest is not None:
                    with (dest / name).open("xb") as f:
                        f.write(body)
                    (dest / name).chmod(0o444)
            for required in ["train.py", "compete.py"]:
                if required not in z.namelist() or not z.getinfo(required).file_size:
                    raise ValueError("Include train.py and compete.py at the root of the ZIP")
    except (zipfile.BadZipFile, RuntimeError, EOFError, zlib.error, struct.error) as exc:
        raise ValueError("Invalid ZIP archive") from exc


def save_source(data):
    unpack(data)
    digest = hashlib.sha256(data).hexdigest()
    key = "sources/" + digest + ".zip"
    b = remote()
    if b is not None:
        from google.api_core.exceptions import PreconditionFailed

        try:
            b.blob(key).upload_from_string(data, if_generation_match=0)
        except PreconditionFailed:
            pass
    else:
        path = store.ROOT / key
        path.parent.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            f.write(data)
        Path(f.name).replace(path)
    return digest


def prepare(digest, dest):
    if not re.fullmatch("[0-9a-f]{64}", digest):
        raise RuntimeError("Invalid source digest")
    key = "sources/" + digest + ".zip"
    b = remote()
    data = b.blob(key).download_as_bytes() if b is not None else (store.ROOT / key).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise RuntimeError("Agent archive changed")
    unpack(data, dest)
    dest.chmod(0o755)


def model_key(cid, name, digest):
    return f"models/{cid}/{name}/{digest}"


def part_key(cid, index, generation, offset):
    return f"matches/{cid}/{index}/{generation}/{offset}.gz"


class Recorder:
    """Upload complete JSONL chunks in order, outside the agent decision clock."""

    def __init__(self, stack, cid, index, fixture):
        self.bucket = remote()
        if self.bucket is None:
            return
        self.pool = stack.enter_context(ThreadPoolExecutor(max_workers=1))
        self.pending = None
        self.lines = []
        self.offset = 0
        self.last = 0
        self.fixture = fixture
        self.key = lambda n: part_key(cid, index, fixture["recording"], n)

    def append(self, line):
        if self.bucket is None:
            return
        self.lines.append(line)
        if len(self.lines) >= 100 or time.monotonic() - self.last >= 2:
            self.flush()

    def flush(self):
        if self.bucket is None:
            return
        if self.pending:
            self.pending.result()
        if self.lines:
            blob = self.bucket.blob(self.key(self.offset))
            body = "".join(self.lines).encode()
            self.pending = self.pool.submit(lambda: blob.upload_from_string(gzip.compress(body, 2)))
            self.last = time.monotonic()
            self.lines.clear()
            self.offset += 1

    def finish(self):
        if self.bucket is not None:
            self.flush()
            self.pending.result()
            self.fixture["parts"] = self.offset


def read_part(cid, index, fixture, offset):
    from google.api_core.exceptions import NotFound

    key = part_key(cid, index, fixture["recording"], offset)
    try:
        return gzip.decompress(remote().blob(key).download_as_bytes())
    except NotFound:
        return None
