"""Small shared file helpers: UTC timestamps and hashed JSON writes."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check_relpath(rel: str) -> str:
    """Reject absolute paths and .. so copies stay inside .proofloop/."""
    if Path(rel).is_absolute() or ".." in Path(rel).parts:
        raise ValueError(f"path must be relative to the project root: {rel}")
    return rel


def write_json(path: Path, obj) -> str:
    """Write obj as pretty JSON with LF endings; return the sha256 of the bytes written."""
    data = (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return sha256_bytes(data)
