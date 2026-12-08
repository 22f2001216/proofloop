"""Pre-registration: freeze hypothesis, criteria and file hashes before the agent works. Format: docs/schema.md section 2."""

import csv
import secrets
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from proofloop import ledger
from proofloop._io import check_relpath, sha256_bytes, write_json

_ML_KEYS = ("eval_csv", "id_column", "label_column", "predictions_path", "prediction_column", "metrics_path", "metric")
_TESTS_KEYS = ("paths", "junit_path")
_ROLES = ("test", "eval", "code", "other")


def _require(block, keys, name):
    if not isinstance(block, dict):
        raise ValueError(f"kind requires a {name} block")
    missing = [k for k in keys if k not in block]
    if missing:
        raise ValueError(f"{name} block missing {missing}")


def _test_files(root: Path, rel: str) -> list[str]:
    p = root / rel
    if p.is_dir():
        return sorted(f.relative_to(root).as_posix() for f in p.rglob("*.py"))
    return [rel]


def _eval_ids(path: Path, id_column: str) -> list[str]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if id_column not in (reader.fieldnames or []):
            raise ValueError(f"id column {id_column!r} not in {path.name}")
        return sorted(row[id_column] for row in reader)


def _collect(root: Path, paths: list[str]) -> list[str]:
    cmd = [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", "--rootdir", str(root), *paths]
    out = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
    if out.returncode not in (0, 5):  # 5 = no tests collected
        raise ValueError(f"pytest collection failed:\n{out.stdout}{out.stderr}")
    return [line.strip().replace("\\", "/") for line in out.stdout.splitlines() if "::" in line]


def _git_head(root: Path):
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True)
    except FileNotFoundError:
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def create_lock(root: Path, kind: str, hypothesis: str, criteria: list[dict], files: dict[str, str],
                ml: dict | None = None, tests: dict | None = None, source: str = "cli") -> dict:
    """Lock a new run: hash and copy files, record the eval/test set, write lock.json and `current`, log run.locked."""
    root = Path(root)
    if kind not in ("ml", "tests"):
        raise ValueError(f"kind must be 'ml' or 'tests', got {kind!r}")
    roles = dict(files)
    if kind == "ml":
        _require(ml, _ML_KEYS, "ml")
        if ml["metric"] != "accuracy":
            raise ValueError(f"metric must be 'accuracy' (the only one C6 recomputes), got {ml['metric']!r}")
        roles[ml["eval_csv"]] = "eval"
    else:
        _require(tests, _TESTS_KEYS, "tests")
        for rel in tests["paths"]:
            roles.update({f: "test" for f in _test_files(root, rel)})
    for rel, role in roles.items():
        check_relpath(rel)
        if role not in _ROLES:
            raise ValueError(f"bad role {role!r} for {rel}")
        if not (root / rel).is_file():
            raise ValueError(f"file not found: {rel}")

    now = datetime.now(timezone.utc)
    run_id = f"{now:%Y%m%d-%H%M%S}-{kind}-{secrets.token_hex(2)}"
    run_dir = root / ".proofloop" / "runs" / run_id
    locked_dir = run_dir / "locked"

    locked_files = {}
    for rel, role in roles.items():
        data = (root / rel).read_bytes()  # raw bytes: CRLF and LF files hash differently on purpose
        dest = locked_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        locked_files[rel] = {"sha256": sha256_bytes(data), "role": role}

    ml_block = tests_block = None
    if kind == "ml":
        ids = _eval_ids(root / ml["eval_csv"], ml["id_column"])
        ids_bytes = ("\n".join(ids) + "\n").encode("utf-8") if ids else b""
        (locked_dir / "eval_ids.txt").write_bytes(ids_bytes)
        ml_block = {**{k: ml[k] for k in _ML_KEYS}, "row_count": len(ids), "ids_sha256": sha256_bytes(ids_bytes)}
    else:
        collected = _collect(root, tests["paths"])
        tests_block = {"paths": tests["paths"], "collected_count": len(collected),
                       "collected_ids": collected, "junit_path": tests["junit_path"]}

    lock = {
        "schema_version": 1, "run_id": run_id, "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "kind": kind, "hypothesis": hypothesis, "success_criteria": criteria,
        "locked_files": locked_files, "ml": ml_block, "tests": tests_block,
        "git_head": _git_head(root), "ledger_head": ledger.head(root),
    }
    lock_sha = write_json(run_dir / "lock.json", lock)
    (root / ".proofloop" / "current").write_text(run_id + "\n", encoding="utf-8")
    ledger.append(root, source, "run.locked", {"lock_sha256": lock_sha}, run_id=run_id)
    return lock
