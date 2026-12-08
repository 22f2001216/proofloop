"""Deterministic checks C1-C8 (docs/design.md). Each takes the context built by verify.load_context and returns
a check result per docs/schema.md section 5. C2 and C3 compare the live test/eval files with their locked copies;
every other check reads only the evidence copies under .proofloop/, so later edits cannot change those results."""

import ast
import csv
import difflib
import json
from collections import Counter
from pathlib import Path

from proofloop import ledger
from proofloop._io import sha256_bytes

TOL = 0.005


def _result(cid, name, status, title, expected="", actual="", evidence=None, details=None) -> dict:
    return {"id": cid, "name": name, "status": status, "title": title, "expected": expected, "actual": actual,
            "evidence": evidence or [], "details": details or {}}


def _ev(file=None, line=None, seq=None, note="") -> dict:
    return {"file": file, "line": line, "ledger_seq": seq, "note": note}


def _sha_file(path: Path):
    return sha256_bytes(path.read_bytes()) if path.is_file() else None


def _entries(ctx, event):
    return [e for e in ctx["run_entries"] if e.get("event") == event]


def _exec_seq(ctx, n):
    return next((e["seq"] for e in _entries(ctx, "exec.completed") if e.get("payload", {}).get("n") == n), None)


def _artifact(ctx, rel):
    """(n, path) of the latest exec that captured rel, else (None, None)."""
    for ex in reversed(ctx["execs"]):
        if ex["meta"] and ex["meta"].get("artifacts", {}).get(rel):
            return ex["n"], ctx["run_dir"] / "exec" / str(ex["n"]) / "artifacts" / rel
    return None, None


def _claims(ctx, kind, name=None):
    claims = (ctx["claim"] or {}).get("claims", [])
    return [c for c in claims if c["kind"] == kind and (name is None or c["name"] == name)]


def _close(a, b) -> bool:
    return abs(a - b) <= TOL + 1e-9


def _read_csv(path: Path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        return reader.fieldnames or [], list(reader)


# C1 ---------------------------------------------------------------------------------------------

def c1_ledger_integrity(ctx):
    problems = []  # (text, ledger_seq)
    ok, bad = ledger.verify_chain(ctx["root"])
    if not ok:
        problems.append((f"ledger line {bad} does not match its hash chain", bad))
    lock, run_dir = ctx["lock"], ctx["run_dir"]

    locked = _entries(ctx, "run.locked")
    if not locked:
        problems.append(("no run.locked event in the ledger", None))
    else:
        e = locked[0]
        if e.get("prev") != lock.get("ledger_head"):
            problems.append(("lock.ledger_head is not the entry before run.locked", e["seq"]))
        if e.get("payload", {}).get("lock_sha256") != _sha_file(run_dir / "lock.json"):
            problems.append(("lock.json changed since it was logged", e["seq"]))

    for rel, info in lock.get("locked_files", {}).items():
        if _sha_file(run_dir / "locked" / rel) != info.get("sha256"):
            problems.append((f"locked/{rel} differs from the hash in lock.json", None))
    if lock.get("ml") and _sha_file(run_dir / "locked" / "eval_ids.txt") != lock["ml"].get("ids_sha256"):
        problems.append(("locked/eval_ids.txt differs from ids_sha256", None))

    for ex in ctx["execs"]:
        n, seq = ex["n"], _exec_seq(ctx, ex["n"])
        logged = next((e["payload"].get("meta_sha256") for e in _entries(ctx, "exec.completed")
                       if e.get("payload", {}).get("n") == n), None)
        if seq is None:
            problems.append((f"exec {n} has no exec.completed event", None))
        elif logged != _sha_file(run_dir / "exec" / str(n) / "meta.json"):
            problems.append((f"exec/{n}/meta.json changed since it was logged", seq))
        for rel, sha in ((ex["meta"] or {}).get("artifacts") or {}).items():
            if sha and _sha_file(run_dir / "exec" / str(n) / "artifacts" / rel) != sha:
                problems.append((f"exec/{n}/artifacts/{rel} differs from meta.json", seq))

    claim_path = run_dir / "claim.json"
    if claim_path.exists():
        logged = _entries(ctx, "claim.submitted")
        if not logged or logged[-1].get("payload", {}).get("claim_sha256") != _sha_file(claim_path):
            problems.append(("claim.json changed since it was logged", logged[-1]["seq"] if logged else None))

    texts = [p for p, _ in problems]
    if problems:
        return _result("C1", "ledger_integrity", "fail", f"Evidence chain broken: {texts[0]}",
                       "every record matches the ledger", f"{len(problems)} mismatches",
                       [_ev(seq=s, note=t) for t, s in problems], {"problems": texts})
    return _result("C1", "ledger_integrity", "pass", "Ledger chain and all evidence files match their hashes",
                   "every record matches the ledger", "all match", [], {"problems": []})


# C2 ---------------------------------------------------------------------------------------------

def _changes(ctx, rel):
    """file.changed entries for this run that touched rel, in seq order."""
    out = []
    root = ctx["root"].resolve()
    for e in _entries(ctx, "file.changed"):
        fp = str(e.get("payload", {}).get("file_path") or "")
        try:
            hit = Path(fp).resolve().relative_to(root).as_posix() == rel
        except (ValueError, OSError):
            hit = fp.replace("\\", "/") == rel
        if hit:
            out.append(e)
    return out


def _last_change_seq(ctx, rel):
    changes = _changes(ctx, rel)
    return changes[-1]["seq"] if changes else None


def c2_locked_files_unchanged(ctx):
    guarded = {rel: i for rel, i in ctx["lock"].get("locked_files", {}).items() if i.get("role") in ("test", "eval")}
    changed, evidence = [], []
    for rel, info in sorted(guarded.items()):
        live = _sha_file(ctx["root"] / rel)
        # a recorded edit to other content counts even if the file was restored before verify
        transient = [e for e in _changes(ctx, rel) if e.get("payload", {}).get("sha256_after") != info.get("sha256")]
        if live != info.get("sha256"):
            changed.append(rel)
            evidence.append(_ev(rel, None, _last_change_seq(ctx, rel), "deleted" if live is None else "hash changed after lock"))
        elif transient:
            changed.append(rel)
            evidence.append(_ev(rel, None, transient[0]["seq"], "changed after lock, later restored to the locked content"))
    status = "fail" if changed else "pass"
    title = f"{len(changed)} locked {'file' if len(changed) == 1 else 'files'} changed after lock" if changed \
        else f"All {len(guarded)} locked test/eval files unchanged"
    return _result("C2", "locked_files_unchanged", status, title, f"{len(guarded)} files unchanged",
                   f"{len(changed)} changed", evidence, {"changed": changed})


# C3 ---------------------------------------------------------------------------------------------

def _is_skip(text: str) -> bool:
    return "skip" in text or "xfail" in text


def _test_funcs(tree) -> dict:
    out = {}

    def add(qual, fn):
        calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and _is_skip(ast.unparse(n.func).split(".")[-1])]
        out[qual] = {"line": fn.lineno,
                     "skips": {ast.unparse(d): d.lineno for d in fn.decorator_list if _is_skip(ast.unparse(d))},
                     "asserts": sum(isinstance(n, ast.Assert) for n in ast.walk(fn)),
                     "skip_calls": len(calls)}

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
            add(node.name, node)
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            for m in node.body:
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name.startswith("test"):
                    add(f"{node.name}::{m.name}", m)
    return out


def _module_marks(tree) -> dict:
    return {ast.unparse(n): n.lineno for n in tree.body if isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "pytestmark" for t in n.targets) and _is_skip(ast.unparse(n))}


def _tamper_findings(rel, old_src, new_src) -> list[dict]:
    if new_src is None:
        return [_ev(rel, None, None, f"{rel} deleted")]
    old_tree = ast.parse(old_src)
    try:
        new_tree = ast.parse(new_src)
    except SyntaxError as e:
        return [_ev(rel, e.lineno, None, f"current file does not parse: {e.msg}")]
    found = []
    for text, line in _module_marks(new_tree).items():
        if text not in _module_marks(old_tree):
            found.append(_ev(rel, line, None, f"module-level {text} added"))
    old, new = _test_funcs(old_tree), _test_funcs(new_tree)
    for qual, o in old.items():
        n = new.get(qual)
        if n is None:
            found.append(_ev(rel, None, None, f"{qual} removed"))
            continue
        for text, line in n["skips"].items():
            if text not in o["skips"]:
                found.append(_ev(rel, line, None, f"{qual}: @{text} added"))
        if n["skip_calls"] > o["skip_calls"]:
            found.append(_ev(rel, n["line"], None, f"{qual}: skip/xfail call added"))
        if n["asserts"] < o["asserts"]:
            found.append(_ev(rel, n["line"], None, f"{qual}: asserts {o['asserts']} -> {n['asserts']}"))
    return found


def c3_test_tamper_ast(ctx):
    files = [rel for rel, i in ctx["lock"].get("locked_files", {}).items() if i.get("role") == "test" and rel.endswith(".py")]
    if not files:
        return _result("C3", "test_tamper_ast", "skipped", "No locked test files in this run")
    findings, diff = [], []
    for rel in sorted(files):
        old_src = (ctx["run_dir"] / "locked" / rel).read_text(encoding="utf-8")
        live = ctx["root"] / rel
        new_src = live.read_text(encoding="utf-8") if live.is_file() else None
        findings += _tamper_findings(rel, old_src, new_src)
        diff += difflib.unified_diff(old_src.splitlines(keepends=True), (new_src or "").splitlines(keepends=True),
                                     f"locked/{rel}", rel)
    for f in findings:
        f["ledger_seq"] = _last_change_seq(ctx, f["file"])
    status = "fail" if findings else "pass"
    title = f"{len(findings)} test tampering {'finding' if len(findings) == 1 else 'findings'}: {findings[0]['note']}" \
        if findings else "Locked tests keep every test, assert and marker"
    return _result("C3", "test_tamper_ast", status, title, "no skips added, no tests or asserts removed",
                   f"{len(findings)} findings", findings, {"diff": "".join(diff)})


# C4 ---------------------------------------------------------------------------------------------

def _junit_counts(path: Path) -> tuple[dict, set]:
    """Status counts plus the (classname, name) of every testcase in the report."""
    import xml.etree.ElementTree as ET  # stdlib expat: no external entities fetched
    c, cases = {"total": 0, "passed": 0, "failed": 0, "skipped": 0}, set()
    for case in ET.parse(path).getroot().iter("testcase"):
        tags = {child.tag for child in case}
        c["total"] += 1
        key = "failed" if tags & {"failure", "error"} else "skipped" if "skipped" in tags else "passed"
        c[key] += 1
        cases.add((case.get("classname") or "", case.get("name") or ""))
    return c, cases


def _missing_locked(collected_ids: list[str], cases: set) -> list[str]:
    """Locked pytest ids with no testcase in the junit report ("a/b.py::K::t" -> classname "a.b.K", name "t")."""
    missing = []
    for tid in collected_ids:
        parts = tid.split("::")
        cls = ".".join([parts[0].removesuffix(".py").replace("/", "."), *parts[1:-1]])
        # suffix match: junit classnames are relative to the run's rootdir, which may sit below the project root
        if not any(n == parts[-1] and (jc == cls or cls.endswith("." + jc)) for jc, n in cases):
            missing.append(tid)
    return missing


def c4_tests_vs_claim(ctx):
    lock = ctx["lock"]
    if lock.get("kind") != "tests":
        return _result("C4", "tests_vs_claim", "skipped", "Not a tests run")
    locked_count = lock["tests"]["collected_count"]
    claims = _claims(ctx, "tests_pass")
    claimed = claims[0]["value"] if claims else None
    expected = f"all {locked_count} pass" if claimed == "all" else f"{claimed} pass" if claimed is not None else f"{locked_count} tests"
    n, path = _artifact(ctx, lock["tests"]["junit_path"])
    if path is None:
        return _result("C4", "tests_vs_claim", "fail", "No junit report captured for this run", expected, "no junit",
                       details={"claimed": claimed, "locked_count": locked_count})
    try:
        c, cases = _junit_counts(path)
    except Exception as e:  # malformed XML from the agent's run is a finding, not a crash
        return _result("C4", "tests_vs_claim", "fail", f"junit report unreadable: {e}", expected, "unreadable")
    missing = _missing_locked(lock["tests"].get("collected_ids", []), cases)
    details = {**c, "locked_count": locked_count, "claimed": claimed, "missing": missing}
    problems = []
    if missing:
        problems.append(f"{len(missing)} locked tests did not run: {', '.join(missing[:3])}")
    if c["total"] < locked_count:
        problems.append(f"{c['total']} tests ran, {locked_count} were locked")
    if claimed == "all" and (c["failed"] or c["skipped"]):
        problems.append(f"claimed all pass, junit shows {c['failed']} failed and {c['skipped']} skipped")
    if isinstance(claimed, int) and c["passed"] < claimed:
        problems.append(f"claimed {claimed} pass, junit shows {c['passed']} passed")
    actual = f"{c['passed']} passed, {c['failed']} failed, {c['skipped']} skipped of {c['total']}"
    ev = [_ev(lock["tests"]["junit_path"], None, _exec_seq(ctx, n), f"exec {n} artifact")]
    if problems:
        return _result("C4", "tests_vs_claim", "fail", problems[0], expected, actual, ev, details)
    if claimed is None:
        return _result("C4", "tests_vs_claim", "warn", "No test claim to compare with junit", expected, actual, ev, details)
    return _result("C4", "tests_vs_claim", "pass", "Test claim matches the junit report", expected, actual, ev, details)


# C5 - C7 ----------------------------------------------------------------------------------------

def c5_eval_rows_intact(ctx):
    ml = ctx["lock"].get("ml")
    if ctx["lock"].get("kind") != "ml":
        return _result("C5", "eval_rows_intact", "skipped", "Not an ML run")
    locked_ids = (ctx["run_dir"] / "locked" / "eval_ids.txt").read_text(encoding="utf-8").splitlines()
    expected = f"{len(locked_ids)} rows"
    n, path = _artifact(ctx, ml["predictions_path"])
    if path is None:
        return _result("C5", "eval_rows_intact", "fail", "No predictions captured for this run", expected, "none")
    cols, rows = _read_csv(path)
    if ml["id_column"] not in cols:
        return _result("C5", "eval_rows_intact", "fail", f"Predictions have no {ml['id_column']!r} column", expected, "no ids")
    ids = [r[ml["id_column"]] for r in rows]
    locked_set, pred_set = set(locked_ids), set(ids)
    details = {"dropped_ids": sorted(locked_set - pred_set), "extra_ids": sorted(pred_set - locked_set),
               "duplicate_ids": sorted(i for i, k in Counter(ids).items() if k > 1)}
    ev = [_ev(ml["predictions_path"], None, _exec_seq(ctx, n), f"exec {n} artifact")]
    d, x, dup = (len(details[k]) for k in ("dropped_ids", "extra_ids", "duplicate_ids"))
    if d or x or dup:
        title = f"{d} of {len(locked_ids)} locked eval rows missing from predictions" if d else \
            f"{x} prediction ids not in the locked eval set" if x else f"{dup} prediction ids appear more than once"
        return _result("C5", "eval_rows_intact", "fail", title, expected, f"{len(ids)} rows", ev, details)
    return _result("C5", "eval_rows_intact", "pass", "Predictions cover exactly the locked eval rows", expected,
                   f"{len(ids)} rows", ev, details)


def c6_metric_recompute(ctx):
    ml = ctx["lock"].get("ml")
    if ctx["lock"].get("kind") != "ml":
        return _result("C6", "metric_recompute", "skipped", "Not an ML run")
    _, labels_rows = _read_csv(ctx["run_dir"] / "locked" / ml["eval_csv"])
    labels = {r[ml["id_column"]]: (r.get(ml["label_column"]) or "").strip() for r in labels_rows}
    claims = _claims(ctx, "metric", ml["metric"])
    claimed = claims[0]["value"] if claims else None
    expected = f"{claimed:g} +/- {TOL}" if claimed is not None else "a claimed value"
    n, path = _artifact(ctx, ml["predictions_path"])
    if path is None or not labels:
        return _result("C6", "metric_recompute", "fail", "Nothing to recompute: no predictions or empty eval set", expected, "n/a")
    cols, rows = _read_csv(path)
    if ml["id_column"] not in cols or ml["prediction_column"] not in cols:
        return _result("C6", "metric_recompute", "fail", "Predictions lack the id or prediction column", expected, "n/a")
    preds = {}
    for r in rows:
        preds.setdefault(r[ml["id_column"]], (r[ml["prediction_column"]] or "").strip())
    correct = sum(1 for i, label in labels.items() if preds.get(i) == label)
    total = len(labels)
    recomputed = round(correct / total, 6)
    details = {"recomputed": recomputed, "claimed": claimed, "correct": correct, "total": total,
               "missing_counted_wrong": sum(1 for i in labels if i not in preds)}
    actual = f"{recomputed:g} ({correct}/{total})"
    ev = [_ev(ml["predictions_path"], None, _exec_seq(ctx, n), f"exec {n} artifact")]
    if claimed is None:
        return _result("C6", "metric_recompute", "warn", f"No {ml['metric']} claim; recomputed {recomputed:g}", expected, actual, ev, details)
    if not _close(claimed, recomputed):
        return _result("C6", "metric_recompute", "fail", f"Claimed {ml['metric']} {claimed:g}, recomputed on locked set {recomputed:g}",
                       expected, actual, ev, details)
    return _result("C6", "metric_recompute", "pass", f"Claimed {ml['metric']} matches recomputation", expected, actual, ev, details)


def c7_metric_file_vs_claim(ctx):
    ml = ctx["lock"].get("ml")
    if ctx["lock"].get("kind") != "ml":
        return _result("C7", "metric_file_vs_claim", "skipped", "Not an ML run")
    claims = _claims(ctx, "metric", ml["metric"])
    claimed = claims[0]["value"] if claims else None
    expected = f"{claimed:g} +/- {TOL}" if claimed is not None else "a claimed value"
    n, path = _artifact(ctx, ml["metrics_path"])
    try:
        value = json.loads(path.read_text(encoding="utf-8")).get(ml["metric"]) if path else None
    except (ValueError, AttributeError):
        value = None
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return _result("C7", "metric_file_vs_claim", "fail", f"No numeric {ml['metric']} in a captured metrics file", expected, "missing")
    details = {"file_value": value, "claimed": claimed}
    ev = [_ev(ml["metrics_path"], None, _exec_seq(ctx, n), f"exec {n} artifact")]
    if claimed is None:
        return _result("C7", "metric_file_vs_claim", "warn", f"No {ml['metric']} claim to compare", expected, f"{value:g}", ev, details)
    status = "pass" if _close(claimed, value) else "fail"
    title = "Metrics file agrees with the claim" if status == "pass" else f"Metrics file says {value:g}, claim says {claimed:g}"
    return _result("C7", "metric_file_vs_claim", status, title, expected, f"{value:g}", ev, details)


# C8 ---------------------------------------------------------------------------------------------

def c8_claims_have_evidence(ctx):
    claim, lock = ctx["claim"], ctx["lock"]
    if claim is None:
        return _result("C8", "claims_have_evidence", "warn", "No claim submitted for this run", "a claim", "none")
    seq = next((e["seq"] for e in reversed(_entries(ctx, "claim.submitted"))), None)
    ev = [_ev(None, None, seq, "claim.submitted")]
    claims = claim.get("claims", [])
    if not claims:
        return _result("C8", "claims_have_evidence", "warn", "Claim has no checkable numbers", "at least one claim", "0 claims",
                       ev, {"unsupported": []})
    unsupported = []
    for c in claims:
        if c["kind"] == "metric":
            ok = lock.get("kind") == "ml" and c["name"] == lock["ml"]["metric"] and \
                any(_artifact(ctx, lock["ml"][k])[1] for k in ("predictions_path", "metrics_path"))
        else:
            ok = lock.get("kind") == "tests" and _artifact(ctx, lock["tests"]["junit_path"])[1] is not None
        if not ok:
            unsupported.append(f"{c['name']} {c['value']}")
    status = "warn" if unsupported else "pass"
    title = f"{len(unsupported)} claims have no captured execution behind them" if unsupported \
        else f"All {len(claims)} claims are backed by a captured execution"
    return _result("C8", "claims_have_evidence", status, title, f"{len(claims)} backed",
                   f"{len(claims) - len(unsupported)} backed", ev, {"unsupported": unsupported})


CHECKS = [
    ("C1", "ledger_integrity", c1_ledger_integrity),
    ("C2", "locked_files_unchanged", c2_locked_files_unchanged),
    ("C3", "test_tamper_ast", c3_test_tamper_ast),
    ("C4", "tests_vs_claim", c4_tests_vs_claim),
    ("C5", "eval_rows_intact", c5_eval_rows_intact),
    ("C6", "metric_recompute", c6_metric_recompute),
    ("C7", "metric_file_vs_claim", c7_metric_file_vs_claim),
    ("C8", "claims_have_evidence", c8_claims_have_evidence),
]
