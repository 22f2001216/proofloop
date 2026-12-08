"""Attach the verifier subagent's narrative to report.json (docs/schema.md section 5). Never touches the verdict."""

from __future__ import annotations

import json
import re
from pathlib import Path

from proofloop import ledger
from proofloop._io import sha256_bytes, utc_now, write_json

CITE = re.compile(r"\[(C\d+)\b[^\]]*\]")  # "[C5 demos/ml/eval.csv:12]" or "[C5]"


def annotate(root: Path, run_id: str | None, text: str) -> dict:
    """Validate citations against the report's checks, store the narrative, log its hash. Returns the narrative."""
    run_id = run_id or ledger.current_run(root)
    if not run_id:
        raise ValueError("no current run; pass a run id")
    path = Path(root) / ".proofloop" / "runs" / run_id / "report.json"
    if not path.is_file():
        raise ValueError(f"no report for run {run_id}; run `proofloop verify {run_id}` first")
    text = text.strip()
    if not text:
        raise ValueError("narrative is empty")
    report = json.loads(path.read_text(encoding="utf-8"))
    cites = sorted(set(CITE.findall(text)), key=lambda c: int(c[1:]))
    if not cites:
        raise ValueError("narrative cites no checks; end each sentence with [C# file:line]")
    unknown = sorted(set(cites) - {c["id"] for c in report["checks"]})
    if unknown:
        raise ValueError(f"narrative cites checks not in report: {', '.join(unknown)}")
    narrative = {"text": text, "author": "proofloop-verifier", "annotated_at": utc_now(), "cites": cites}
    report["narrative"] = narrative
    write_json(path, report)
    ledger.append(root, "cli", "report.annotated", {"narrative_sha256": sha256_bytes(text.encode("utf-8"))}, run_id=run_id)
    return narrative
