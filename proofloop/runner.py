"""Run a command for a locked run and keep its output and artifacts as evidence. Format: docs/schema.md section 3."""

import json
import shutil
import subprocess
from pathlib import Path

from proofloop import ledger
from proofloop._io import check_relpath, sha256_bytes, utc_now, write_json


def _auto_artifacts(lock: dict) -> list[str]:
    if lock["kind"] == "ml":
        return [lock["ml"]["predictions_path"], lock["ml"]["metrics_path"]]
    return [lock["tests"]["junit_path"]]


def _next_exec_dir(run_dir: Path) -> tuple[int, Path]:
    n = 1
    while True:
        d = run_dir / "exec" / str(n)
        try:
            d.mkdir(parents=True)  # atomic claim of n, safe against a concurrent run_cmd
            return n, d
        except FileExistsError:
            n += 1


def run_cmd(root: Path, run_id: str, argv: list[str], artifacts: list[str], source: str = "cli") -> dict:
    """Run argv in the project root, store stdout/stderr/artifacts under exec/<n>/, log exec.completed."""
    root = Path(root)
    run_dir = root / ".proofloop" / "runs" / run_id
    lock_path = run_dir / "lock.json"
    if not lock_path.is_file():
        raise ValueError(f"unknown run: {run_id}")
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    declared = [check_relpath(r) for r in dict.fromkeys([*artifacts, *_auto_artifacts(lock)])]

    n, exec_dir = _next_exec_dir(run_dir)
    started = utc_now()
    try:
        proc = subprocess.run(argv, cwd=root, capture_output=True)
        code, out, err = proc.returncode, proc.stdout, proc.stderr
    except OSError as e:
        code, out, err = 127, b"", f"proofloop: could not start {argv[0]!r}: {e}\n".encode("utf-8")
    ended = utc_now()
    (exec_dir / "stdout.txt").write_bytes(out)
    (exec_dir / "stderr.txt").write_bytes(err)

    arts = {}
    for rel in declared:
        src = root / rel
        if src.is_file():
            dest = exec_dir / "artifacts" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            arts[rel] = sha256_bytes(dest.read_bytes())
        else:
            arts[rel] = None

    meta = {
        "schema_version": 1, "run_id": run_id, "n": n, "argv": list(argv), "cwd": ".",
        "started_at": started, "ended_at": ended, "exit_code": code,
        "stdout_sha256": sha256_bytes(out), "stderr_sha256": sha256_bytes(err), "artifacts": arts,
    }
    meta_sha = write_json(exec_dir / "meta.json", meta)
    ledger.append(root, source, "exec.completed", {"n": n, "exit_code": code, "meta_sha256": meta_sha}, run_id=run_id)
    return meta
