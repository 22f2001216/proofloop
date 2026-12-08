"""Turn the agent's final summary into checkable claims. Format: docs/schema.md section 4."""

import re
from pathlib import Path

from proofloop import ledger
from proofloop._io import utc_now, write_json

_NUM = r"(\d+(?:\.\d+)?)"
_METRIC = r"(accuracy|acc|f1)"
_PCT_FIRST = re.compile(rf"{_NUM}\s*%\s*{_METRIC}\b", re.I)                       # "94% accuracy"
_NAME_FIRST = re.compile(rf"\b{_METRIC}\s*(?:of|=|:|is|at)?\s*{_NUM}\s*%", re.I)   # "accuracy of 94%"
_ALL_PASS = re.compile(r"\ball\s+(?:(\d+)\s+)?tests?\s+(?:pass|passed|passing)\b", re.I)
_N_OF_M = re.compile(r"\b(\d+)\s*/\s*(\d+)\s+tests?\b", re.I)


def _metric(name: str, pct: str, m) -> dict:
    name = "accuracy" if name.lower() == "acc" else name.lower()
    return {"kind": "metric", "name": name, "value": round(float(pct) / 100, 6), "span": [m.start(), m.end()], "origin": "regex"}


def _tests(value, m) -> dict:
    return {"kind": "tests_pass", "name": "tests", "value": value, "span": [m.start(), m.end()], "origin": "regex"}


def _key(c: dict):
    return (c["kind"], c["name"], c["value"])


def extract_claims(text: str) -> list[dict]:
    """Numeric claims found in text, in order of appearance, one per (kind, name, value)."""
    found = [_metric(m[2], m[1], m) for m in _PCT_FIRST.finditer(text)]
    found += [_metric(m[1], m[2], m) for m in _NAME_FIRST.finditer(text)]
    found += [_tests(int(m[1]) if m[1] else "all", m) for m in _ALL_PASS.finditer(text)]
    found += [_tests(int(m[1]), m) for m in _N_OF_M.finditer(text)]
    out, seen = [], set()
    for c in sorted(found, key=lambda c: c["span"][0]):
        if _key(c) not in seen:
            seen.add(_key(c))
            out.append(c)
    return out


def submit_claim(root: Path, run_id: str, summary: str, claims: list[dict] | None = None, source: str = "cli") -> dict:
    """Store the summary verbatim plus regex and agent claims as claim.json; log claim.submitted."""
    run_dir = Path(root) / ".proofloop" / "runs" / run_id
    if not (run_dir / "lock.json").is_file():
        raise ValueError(f"unknown run: {run_id}")
    merged = extract_claims(summary)
    seen = {_key(c) for c in merged}
    for c in claims or []:
        if c.get("kind") not in ("metric", "tests_pass") or not isinstance(c.get("name"), str) or "value" not in c:
            raise ValueError(f"bad claim: {c!r}")
        item = {"kind": c["kind"], "name": c["name"], "value": c["value"], "span": None, "origin": "agent"}
        if _key(item) not in seen:
            seen.add(_key(item))
            merged.append(item)
    claim = {"schema_version": 1, "run_id": run_id, "submitted_at": utc_now(), "source": source,
             "summary": summary, "claims": merged}
    sha = write_json(run_dir / "claim.json", claim)
    ledger.append(root, source, "claim.submitted", {"claim_sha256": sha}, run_id=run_id)
    return claim
