"""Run checks C1-C8 for a run, compute the verdict in code, write report.json. Format: docs/schema.md section 5."""

import json
from pathlib import Path

from proofloop import ledger
from proofloop._io import utc_now, write_json
from proofloop.checks import CHECKS


def _load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None  # missing or corrupt evidence: C1 reports the hash mismatch


def _ledger_entries(root: Path) -> list[dict]:
    path = root / ".proofloop" / "ledger.jsonl"
    entries = []
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        try:
            entries.append(json.loads(line))
        except ValueError:
            continue  # C1 reports the broken line
    return entries


def load_context(root: Path, run_id: str | None = None) -> dict:
    root = Path(root)
    run_id = run_id or ledger.current_run(root)
    if not run_id:
        raise ValueError("no current run; pass a run id")
    if Path(run_id).name != run_id or run_id in (".", ".."):
        raise ValueError(f"bad run id: {run_id}")
    run_dir = root / ".proofloop" / "runs" / run_id
    lock = _load_json(run_dir / "lock.json")
    if not isinstance(lock, dict):
        raise ValueError(f"no lock for run {run_id}")
    exec_root = run_dir / "exec"
    ns = sorted(int(d.name) for d in exec_root.iterdir() if d.name.isdigit()) if exec_root.is_dir() else []
    entries = _ledger_entries(root)
    return {"root": root, "run_id": run_id, "run_dir": run_dir, "lock": lock,
            "claim": _load_json(run_dir / "claim.json"),
            "execs": [{"n": n, "meta": _load_json(exec_root / str(n) / "meta.json")} for n in ns],
            "entries": entries, "run_entries": [e for e in entries if e.get("run_id") == run_id]}


def verify(root: Path, run_id: str | None = None, source: str = "cli") -> dict:
    """Verdict comes only from the check statuses: any fail -> EVIDENCE MISMATCH, else any warn -> WARNING."""
    ctx = load_context(root, run_id)
    checks = []
    for cid, name, fn in CHECKS:
        try:
            checks.append(fn(ctx))
        except Exception as e:  # unreadable evidence fails the check instead of crashing verify
            checks.append({"id": cid, "name": name, "status": "fail", "title": f"Check could not run: {e}",
                           "expected": "", "actual": "", "evidence": [], "details": {"error": repr(e)}})
    counts = {s: sum(c["status"] == s for c in checks) for s in ("pass", "warn", "fail", "skipped")}
    verdict = "EVIDENCE MISMATCH" if counts["fail"] else "WARNING" if counts["warn"] else "VERIFIED"
    ok, bad = ledger.verify_chain(ctx["root"])
    report = {
        "schema_version": 1, "run_id": ctx["run_id"], "generated_at": utc_now(), "verdict": verdict,
        "counts": counts, "ledger": {"ok": ok, "length": len(ctx["entries"]), "first_bad_seq": bad},
        "checks": checks,
        "timeline": [{k: v for k, v in e.items() if k != "prev"} for e in ctx["run_entries"]],
        "narrative": None,
    }
    sha = write_json(ctx["run_dir"] / "report.json", report)
    ledger.append(ctx["root"], source, "report.written", {"verdict": verdict, "report_sha256": sha}, run_id=ctx["run_id"])
    return report
