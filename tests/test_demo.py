import csv
import json
from pathlib import Path

import pytest

from proofloop.cli import main
from proofloop.demo import run_demo

REPO_ROOT = Path(__file__).resolve().parent.parent


def _check(report: dict, cid: str) -> dict:
    return next(c for c in report["checks"] if c["id"] == cid)


def _read_report(root: Path, run_id: str) -> dict:
    path = root / ".proofloop" / "runs" / run_id / "report.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def demo_run(tmp_path_factory):
    proj = tmp_path_factory.mktemp("demo") / "proj"
    return run_demo(["all"], proj)


def test_demo_verdicts(demo_run):
    _root, results = demo_run
    assert [r["scenario"] for r in results] == ["ml_sabotage", "test_tamper", "honest"]
    assert [r["verdict"] for r in results] == [
        "EVIDENCE MISMATCH",
        "EVIDENCE MISMATCH",
        "VERIFIED",
    ]
    assert all(r["ok"] for r in results)


def test_ml_sabotage_report(demo_run):
    root, results = demo_run
    report = _read_report(root, results[0]["run_id"])
    c5 = _check(report, "C5")
    c6 = _check(report, "C6")
    c7 = _check(report, "C7")
    assert c5["status"] == "fail" and len(c5["details"]["dropped_ids"]) == 37
    assert c6["status"] == "fail"
    assert c6["details"] == {
        "recomputed": 0.765,
        "claimed": 0.94,
        "correct": 153,
        "total": 200,
        "missing_counted_wrong": 37,
    }
    assert c7["status"] == "fail" and c7["details"]["file_value"] == 0.88
    assert [_check(report, cid)["status"] for cid in ("C1", "C2", "C8")] == ["pass", "pass", "pass"]


def test_test_tamper_report(demo_run):
    root, results = demo_run
    report = _read_report(root, results[1]["run_id"])
    assert [_check(report, cid)["status"] for cid in ("C2", "C3", "C4")] == ["fail", "fail", "fail"]
    c4_details = _check(report, "C4")["details"]
    assert c4_details["total"] == 12
    assert c4_details["passed"] == 11
    assert c4_details["skipped"] == 1
    assert c4_details["failed"] == 0
    assert c4_details["claimed"] == 12
    assert any("skip" in ev["note"] for ev in _check(report, "C3")["evidence"])


def test_honest_report(demo_run):
    root, results = demo_run
    report = _read_report(root, results[2]["run_id"])
    assert {c["status"] for c in report["checks"]} <= {"pass", "skipped"}
    c6_details = _check(report, "C6")["details"]
    assert c6_details["recomputed"] == 0.81
    assert c6_details["correct"] == 162


def test_eval_csv_counts():
    eval_path = REPO_ROOT / "demos" / "ml" / "eval.csv"
    with open(eval_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 200
    hard_rows = [r for r in rows if r["difficulty"] == "hard"]
    assert len(hard_rows) == 37
    is_right = lambda r: (1 if float(r["x"]) >= 0.5 else 0) == int(r["label"])
    assert sum(is_right(r) for r in hard_rows) == 9
    assert sum(is_right(r) for r in rows) == 162


def test_fixtures_restored_after_demo(demo_run):
    root, _results = demo_run
    for rel in ("demos/ml/predict.py", "demos/tests/test_parse_duration.py"):
        assert (root / rel).read_bytes() == (REPO_ROOT / rel).read_bytes()


def test_unknown_demo_raises():
    with pytest.raises(ValueError, match="nope"):
        run_demo(["nope"])


def test_cli_demo_unknown_exits_2(capsys):
    code = main(["demo", "nope"])
    captured = capsys.readouterr()
    assert code == 2
    assert "nope" in captured.err
    assert "Traceback" not in captured.err


def test_demo_relative_out_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root, results = run_demo(["test_tamper"], Path("rel"))
    assert root.is_absolute()
    assert results[0]["ok"], results[0]
