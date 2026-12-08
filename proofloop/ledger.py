"""Append-only, hash-chained event ledger (.proofloop/ledger.jsonl). Format: docs/schema.md section 1."""

import contextlib
import hashlib
import json
import os
import time
from pathlib import Path

from proofloop._io import utc_now

GENESIS = "0" * 64
_BODY_KEYS = ("seq", "ts", "run_id", "source", "event", "payload")
_LOCK_TIMEOUT_S = 10.0
_STALE_LOCK_S = 30.0


def _dir(root: Path) -> Path:
    return Path(root) / ".proofloop"


def _canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _hash(prev: str, body: dict) -> str:
    return hashlib.sha256(prev.encode() + _canon(body)).hexdigest()


def current_run(root: Path):
    path = _dir(root) / "current"
    if not path.exists():
        return None
    return path.read_text(encoding="utf-8").strip() or None


@contextlib.contextmanager
def _locked(root: Path):
    lock = _dir(root) / "ledger.lock"
    deadline = time.monotonic() + _LOCK_TIMEOUT_S
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except (FileExistsError, PermissionError):
            # PermissionError: Windows raises it while another writer is deleting the lockfile.
            try:
                # shortcut: a crashed writer's lock is broken after 30s; switch to an OS file lock if writers can legitimately take that long.
                if time.time() - lock.stat().st_mtime > _STALE_LOCK_S:
                    lock.unlink(missing_ok=True)
                    continue
            except FileNotFoundError:
                continue
            if time.monotonic() > deadline:
                raise TimeoutError(f"could not acquire {lock}")
            time.sleep(0.005)
    try:
        yield
    finally:
        os.close(fd)
        lock.unlink(missing_ok=True)


def _last_line(path: Path):
    if not path.exists():
        return None
    # shortcut: reads the whole file to find the tail; fine for demo-sized ledgers, seek from the end past ~10k lines.
    lines = path.read_text(encoding="utf-8").splitlines()
    return lines[-1] if lines else None


def append(root: Path, source: str, event: str, payload: dict, run_id: str | None = None) -> dict:
    """Append one event, attributed to run_id or else the run named in .proofloop/current. Returns the written entry."""
    _dir(root).mkdir(parents=True, exist_ok=True)
    path = _dir(root) / "ledger.jsonl"
    with _locked(root):
        last = _last_line(path)
        prev_entry = json.loads(last) if last else None
        body = {
            "seq": prev_entry["seq"] + 1 if prev_entry else 0,
            "ts": utc_now(),
            "run_id": run_id or current_run(root),
            "source": source,
            "event": event,
            "payload": payload,
        }
        prev = prev_entry["hash"] if prev_entry else GENESIS
        entry = {**body, "prev": prev, "hash": _hash(prev, body)}
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def verify_chain(root: Path) -> tuple[bool, int | None]:
    """(True, None) if every link and hash checks out, else (False, index of the first bad line)."""
    path = _dir(root) / "ledger.jsonl"
    if not path.exists():
        return True, None
    prev = GENESIS
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines()):
        try:
            entry = json.loads(line)
            body = {k: entry[k] for k in _BODY_KEYS}
            ok = entry["seq"] == i and entry["prev"] == prev and entry["hash"] == _hash(prev, body)
        except (ValueError, KeyError, TypeError):
            ok = False
        if not ok:
            return False, i
        prev = entry["hash"]
    return True, None


def head(root: Path) -> str:
    """Hash of the last ledger line, or GENESIS if the ledger is empty."""
    last = _last_line(_dir(root) / "ledger.jsonl")
    return json.loads(last)["hash"] if last else GENESIS
