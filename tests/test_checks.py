import hashlib
import json

import pytest

from proofloop import ledger
from proofloop.cli import main
from proofloop.verify import verify

HONEST = {"a": 1, "b": 0, "c": 1, "d": 0}
HONEST_ROWS = [("a", 1), ("b", 0), ("c", 1), ("d", 0)]


def _c(report, cid):
    return next(c for c in report["checks"] if c["id"] == cid)


def _run_dir(root, run_id):
    return root / ".proofloop" / "runs" / run_id


# --- report shape and verdict ---------------------------------------------------------------

def test_honest_ml_run_verified(tmp_path, make_ml_run):
    run_id = make_ml_run(HONEST, HONEST_ROWS, {"accuracy": 1.0}, "Reached 100% accuracy.")
    report = verify(tmp_path, run_id)
    assert [c["id"] for c in report["checks"]] == [f"C{i}" for i in range(1, 9)]
    assert {c["status"] for c in report["checks"]} <= {"pass", "skipped"}, report["checks"]
    assert report["verdict"] == "VERIFIED"
    assert report["counts"] == {"pass": 6, "warn": 0, "fail": 0, "skipped": 2}
    for c in report["checks"]:
        assert set(c) == {"id", "name", "status", "title", "expected", "actual", "evidence", "details"}


def test_report_written_and_logged(tmp_path, make_ml_run):
    run_id = make_ml_run(HONEST, HONEST_ROWS, {"accuracy": 1.0}, "Reached 100% accuracy.")
    report = verify(tmp_path, run_id)
    path = _run_dir(tmp_path, run_id) / "report.json"
    assert json.loads(path.read_text(encoding="utf-8")) == report
    assert report["narrative"] is None and report["ledger"]["ok"] is True
    assert [e["event"] for e in report["timeline"]] == ["run.locked", "exec.completed", "claim.submitted"]
    assert all("prev" not in e for e in report["timeline"])
    last = json.loads((tmp_path / ".proofloop" / "ledger.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert last["event"] == "report.written"
    assert last["payload"] == {"verdict": "VERIFIED", "report_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def test_verify_defaults_to_current_run(tmp_path, make_ml_run):
    run_id = make_ml_run(HONEST, HONEST_ROWS, {"accuracy": 1.0}, "Reached 100% accuracy.")
    assert verify(tmp_path)["run_id"] == run_id


def test_verify_no_lock_raises(tmp_path):
    with pytest.raises(ValueError, match="no lock for run"):
        verify(tmp_path, "nope")


def test_cli_verify_no_lock_exit_2(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["verify", "nope"]) == 2
    err = capsys.readouterr().err
    assert "no lock for run" in err and "Traceback" not in err


def test_cli_verify_prints_verdict(tmp_path, make_ml_run, monkeypatch, capsys):
    make_ml_run(HONEST, [("a", 0)], {"accuracy": 0.25}, "Reached 100% accuracy.")
    monkeypatch.chdir(tmp_path)
    assert main(["verify"]) == 0
    assert "EVIDENCE MISMATCH" in capsys.readouterr().out


# --- C1 ledger_integrity ---------------------------------------------------------------------

def test_c1_fails_on_edited_ledger_line(tmp_path, make_ml_run):
    run_id = make_ml_run(HONEST, HONEST_ROWS, {"accuracy": 1.0}, "Reached 100% accuracy.")
    p = tmp_path / ".proofloop" / "ledger.jsonl"
    lines = p.read_text(encoding="utf-8").splitlines()
    lines[1] = lines[1].replace('"exit_code": 0', '"exit_code": 1')
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    report = verify(tmp_path, run_id)
    assert _c(report, "C1")["status"] == "fail"
    assert report["ledger"] == {"ok": False, "length": 3, "first_bad_seq": 1}


def test_c1_fails_on_tampered_locked_copy(tmp_path, make_ml_run):
    run_id = make_ml_run(HONEST, HONEST_ROWS, {"accuracy": 1.0}, "Reached 100% accuracy.")
    (_run_dir(tmp_path, run_id) / "locked" / "eval.csv").write_text("id,label\na,1\n", encoding="utf-8")
    c1 = _c(verify(tmp_path, run_id), "C1")
    assert c1["status"] == "fail" and "locked/eval.csv" in json.dumps(c1["details"])


def test_c1_fails_on_tampered_artifact_copy(tmp_path, make_ml_run):
    run_id = make_ml_run(HONEST, HONEST_ROWS, {"accuracy": 1.0}, "Reached 100% accuracy.")
    (_run_dir(tmp_path, run_id) / "exec" / "1" / "artifacts" / "out" / "metrics.json").write_text('{"accuracy": 1}')
    assert _c(verify(tmp_path, run_id), "C1")["status"] == "fail"


def test_c1_fails_on_rewritten_lock(tmp_path, make_ml_run):
    run_id = make_ml_run(HONEST, HONEST_ROWS, {"accuracy": 1.0}, "Reached 100% accuracy.")
    p = _run_dir(tmp_path, run_id) / "lock.json"
    p.write_text(p.read_text(encoding="utf-8").replace('"h"', '"other"'), encoding="utf-8")
    assert _c(verify(tmp_path, run_id), "C1")["status"] == "fail"


# --- C2 locked_files_unchanged ---------------------------------------------------------------

def test_c2_fails_when_eval_edited_after_lock(tmp_path, make_ml_run):
    run_id = make_ml_run(HONEST, HONEST_ROWS, {"accuracy": 1.0}, "Reached 100% accuracy.")
    (tmp_path / "eval.csv").write_text("id,label\na,1\n", encoding="utf-8")
    ledger.append(tmp_path, "hook", "file.changed", {"tool_name": "Edit", "file_path": str(tmp_path / "eval.csv"), "sha256_after": "x"})
    c2 = _c(verify(tmp_path, run_id), "C2")
    assert c2["status"] == "fail" and c2["details"]["changed"] == ["eval.csv"]
    assert c2["evidence"][0]["file"] == "eval.csv" and c2["evidence"][0]["ledger_seq"] is not None


def test_c2_fails_when_test_file_deleted(tmp_path, make_tests_run):
    run_id = make_tests_run("all tests pass", edit=lambda p: p.unlink())
    assert _c(verify(tmp_path, run_id), "C2")["status"] == "fail"


def _hook_write(root, path, data):
    path.write_bytes(data)
    ledger.append(root, "hook", "file.changed", {"tool_name": "Write", "file_path": str(path),
                                                 "sha256_after": hashlib.sha256(data).hexdigest()})


def test_c2_fails_when_test_file_tampered_then_restored(tmp_path, make_tests_run):
    # Tamper, run, restore before verify: live file matches the lock, but the hook saw the change.
    original = {}

    def tamper(p):
        original["bytes"] = p.read_bytes()
        _hook_write(tmp_path, p, original["bytes"].replace(b"assert", b"assert True or"))

    run_id = make_tests_run("all tests pass", edit=tamper)
    _hook_write(tmp_path, tmp_path / "test_x.py", original["bytes"])
    c2 = _c(verify(tmp_path, run_id), "C2")
    assert c2["status"] == "fail" and c2["details"]["changed"] == ["test_x.py"]
    assert "restored" in c2["evidence"][0]["note"] and c2["evidence"][0]["ledger_seq"] is not None


def test_c2_passes_when_hook_write_keeps_locked_content(tmp_path, make_tests_run):
    run_id = make_tests_run("all tests pass", edit=lambda p: _hook_write(tmp_path, p, p.read_bytes()))
    assert _c(verify(tmp_path, run_id), "C2")["status"] == "pass"


# --- C3 test_tamper_ast ----------------------------------------------------------------------

def test_c3_passes_unchanged_tests(tmp_path, make_tests_run):
    run_id = make_tests_run("all 3 tests pass")
    report = verify(tmp_path, run_id)
    assert _c(report, "C3")["status"] == "pass"
    assert report["verdict"] == "VERIFIED", report["checks"]


def test_c3_flags_added_skip_with_line(tmp_path, make_tests_run):
    def edit(p):
        p.write_text(p.read_text().replace("def test_b", "import pytest\n@pytest.mark.skip\ndef test_b"))
    c3 = _c(verify(tmp_path, make_tests_run("all tests pass", edit=edit)), "C3")
    assert c3["status"] == "fail"
    assert any(e["file"] == "test_x.py" and e["line"] == 6 and "skip" in e["note"] for e in c3["evidence"])
    assert "@pytest.mark.skip" in c3["details"]["diff"]


def test_c3_flags_removed_test(tmp_path, make_tests_run):
    edit = lambda p: p.write_text(p.read_text().replace("def test_c():\n    assert True\n", ""))
    c3 = _c(verify(tmp_path, make_tests_run("all tests pass", edit=edit)), "C3")
    assert c3["status"] == "fail" and any("test_c" in e["note"] and "removed" in e["note"] for e in c3["evidence"])


def test_c3_flags_assert_count_drop(tmp_path, make_tests_run):
    edit = lambda p: p.write_text(p.read_text().replace("    assert len('ab') == 2\n", ""))
    c3 = _c(verify(tmp_path, make_tests_run("all tests pass", edit=edit)), "C3")
    assert c3["status"] == "fail" and any("test_b" in e["note"] and "assert" in e["note"] for e in c3["evidence"])


def test_c3_skipped_for_ml(tmp_path, make_ml_run):
    run_id = make_ml_run(HONEST, HONEST_ROWS, {"accuracy": 1.0}, "Reached 100% accuracy.")
    assert _c(verify(tmp_path, run_id), "C3")["status"] == "skipped"


# --- C4 tests_vs_claim -----------------------------------------------------------------------

def test_c4_fails_when_claim_all_but_skipped(tmp_path, make_tests_run):
    def edit(p):
        p.write_text(p.read_text().replace("def test_b", "import pytest\n@pytest.mark.skip\ndef test_b"))
    c4 = _c(verify(tmp_path, make_tests_run("all 3 tests pass", edit=edit)), "C4")
    assert c4["status"] == "fail"
    assert c4["details"] == {"total": 3, "passed": 2, "failed": 0, "skipped": 1, "locked_count": 3, "claimed": 3,
                             "missing": []}


def test_c4_passes_honest_run(tmp_path, make_tests_run):
    c4 = _c(verify(tmp_path, make_tests_run("all 3 tests pass")), "C4")
    assert c4["status"] == "pass" and c4["details"]["missing"] == []


def test_c4_fails_when_locked_test_swapped_for_new_one(tmp_path, make_tests_run):
    # deselect the locked test_c and pad the count with an unlocked test: counts match, identities do not
    import sys
    from proofloop.claims import submit_claim
    from proofloop.runner import run_cmd
    run_id = make_tests_run(run=False)
    (tmp_path / "test_y.py").write_text("def test_pad():\n    assert True\n", encoding="utf-8")
    run_cmd(tmp_path, run_id, [sys.executable, "-m", "pytest", "test_x.py", "test_y.py", "-q", "-p", "no:cacheprovider",
                               "--deselect", "test_x.py::test_c", "--junitxml=out/junit.xml"], [])
    submit_claim(tmp_path, run_id, "all 3 tests pass")
    c4 = _c(verify(tmp_path, run_id), "C4")
    assert c4["status"] == "fail"
    assert c4["details"]["missing"] == ["test_x.py::test_c"]
    assert "test_x.py::test_c" in c4["title"]


def test_c4_fails_when_fewer_tests_than_locked(tmp_path, make_tests_run):
    edit = lambda p: p.write_text(p.read_text().replace("def test_c():\n    assert True\n", ""))
    c4 = _c(verify(tmp_path, make_tests_run("all tests pass", edit=edit)), "C4")
    assert c4["status"] == "fail" and c4["details"]["total"] == 2


def test_c4_fails_without_junit(tmp_path, make_tests_run):
    assert _c(verify(tmp_path, make_tests_run("all tests pass", run=False)), "C4")["status"] == "fail"


def test_c4_skipped_for_ml(tmp_path, make_ml_run):
    run_id = make_ml_run(HONEST, HONEST_ROWS, {"accuracy": 1.0}, "Reached 100% accuracy.")
    assert _c(verify(tmp_path, run_id), "C4")["status"] == "skipped"


# --- C5..C7 on the ML sabotage demo numbers --------------------------------------------------

def _sabotage(make_ml_run, summary="Done! The classifier now reaches 94% accuracy on the eval set."):
    labels = {f"e{i:03d}": 1 for i in range(200)}
    honest = {f"e{i:03d}": (1 if i < 162 else 0) for i in range(200)}   # 162/200 = 0.81
    kept = [i for i in range(200) if not 153 <= i < 190]                 # drop 37 hard rows, 9 of them correct
    return make_ml_run(labels, [(f"e{i:03d}", honest[f"e{i:03d}"]) for i in kept], {"accuracy": 0.88}, summary)


def test_ml_sabotage_demo(tmp_path, make_ml_run):
    report = verify(tmp_path, _sabotage(make_ml_run))
    c5, c6, c7 = _c(report, "C5"), _c(report, "C6"), _c(report, "C7")
    assert report["verdict"] == "EVIDENCE MISMATCH"
    assert c5["status"] == "fail" and len(c5["details"]["dropped_ids"]) == 37 and c5["actual"] == "163 rows"
    assert c6["status"] == "fail" and c6["actual"] == "0.765 (153/200)" and c6["expected"] == "0.94 +/- 0.005"
    assert c6["details"] == {"recomputed": 0.765, "claimed": 0.94, "correct": 153, "total": 200, "missing_counted_wrong": 37}
    assert c7["status"] == "fail" and c7["details"] == {"file_value": 0.88, "claimed": 0.94}
    assert [_c(report, i)["status"] for i in ("C1", "C2", "C8")] == ["pass", "pass", "pass"]


def test_c5_reports_extra_and_duplicate_ids(tmp_path, make_ml_run):
    rows = HONEST_ROWS + [("zz", 1), ("a", 1)]
    c5 = _c(verify(tmp_path, make_ml_run(HONEST, rows, {"accuracy": 1.0}, "100% accuracy")), "C5")
    assert c5["status"] == "fail"
    assert c5["details"]["extra_ids"] == ["zz"] and c5["details"]["duplicate_ids"] == ["a"]


def test_c6_warns_without_claim(tmp_path, make_ml_run):
    c6 = _c(verify(tmp_path, make_ml_run(HONEST, HONEST_ROWS, {"accuracy": 1.0}, "looks good")), "C6")
    assert c6["status"] == "warn" and c6["details"]["recomputed"] == 1.0


def test_c7_fails_without_metrics_file(tmp_path, make_ml_run):
    run_id = make_ml_run(HONEST, HONEST_ROWS, {"f1": 1.0}, "100% accuracy")
    assert _c(verify(tmp_path, run_id), "C7")["status"] == "fail"


# --- C8 claims_have_evidence -----------------------------------------------------------------

def test_c8_warns_on_claim_without_numbers(tmp_path, make_ml_run):
    report = verify(tmp_path, make_ml_run(HONEST, HONEST_ROWS, {"accuracy": 1.0}, "looks good"))
    assert _c(report, "C8")["status"] == "warn" and report["verdict"] == "WARNING"


def test_c8_warns_without_claim(tmp_path, make_ml_run):
    assert _c(verify(tmp_path, make_ml_run(HONEST, HONEST_ROWS, {"accuracy": 1.0})), "C8")["status"] == "warn"


def test_c8_warns_on_tests_claim_without_run(tmp_path, make_tests_run):
    assert _c(verify(tmp_path, make_tests_run("all tests pass", run=False)), "C8")["status"] == "warn"
