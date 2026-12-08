"""Tests for proofloop annotate (narrative on report.json, docs/schema.md section 5)."""

import hashlib
import io
import json

import pytest

from proofloop import ledger
from proofloop.annotate import annotate
from proofloop.cli import main
from proofloop.verify import verify

LABELS = {"a": 1, "b": 0, "c": 1, "d": 0}
TEXT = "Predictions cover 2 of 4 locked rows [C5 eval.csv:3]. Recomputed accuracy is 0.5, not 1.0 [C6 eval.csv:1]."


def _report(root, run_id):
    return json.loads((root / ".proofloop" / "runs" / run_id / "report.json").read_text(encoding="utf-8"))


@pytest.fixture
def verified_run(tmp_path, make_ml_run):
    run_id = make_ml_run(LABELS, [("a", 1), ("b", 0)], {"accuracy": 1.0}, "Reached 100% accuracy.")
    verify(tmp_path, run_id)
    return run_id


def test_annotate_sets_narrative_and_keeps_verdict(tmp_path, verified_run):
    before = _report(tmp_path, verified_run)
    annotate(tmp_path, verified_run, TEXT)
    after = _report(tmp_path, verified_run)
    assert after["verdict"] == before["verdict"] == "EVIDENCE MISMATCH"
    assert after["checks"] == before["checks"]
    n = after["narrative"]
    assert n["text"] == TEXT and n["author"] == "proofloop-verifier" and n["cites"] == ["C5", "C6"]
    assert n["annotated_at"].endswith("Z")


def test_annotate_logs_narrative_hash(tmp_path, verified_run):
    annotate(tmp_path, verified_run, TEXT)
    last = [json.loads(x) for x in (tmp_path / ".proofloop" / "ledger.jsonl").read_text().splitlines()][-1]
    assert last["event"] == "report.annotated" and last["run_id"] == verified_run
    assert last["payload"] == {"narrative_sha256": hashlib.sha256(TEXT.encode("utf-8")).hexdigest()}
    assert ledger.verify_chain(tmp_path) == (True, None)


@pytest.mark.parametrize("text", ["", "   \n", "No citations at all.", "Bad cite [C9 x.py:1].", "Bad [C0]."])
def test_annotate_rejects_empty_uncited_or_unknown_check(tmp_path, verified_run, text):
    with pytest.raises(ValueError):
        annotate(tmp_path, verified_run, text)
    assert _report(tmp_path, verified_run)["narrative"] is None


def test_annotate_without_report_raises(tmp_path, make_ml_run):
    run_id = make_ml_run(LABELS, [("a", 1)], {"accuracy": 1.0}, "x")
    with pytest.raises(ValueError, match="verify"):
        annotate(tmp_path, run_id, TEXT)


def test_cli_annotate_reads_stdin(tmp_path, verified_run, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.stdin", io.StringIO(TEXT))
    assert main(["annotate", verified_run]) == 0
    assert _report(tmp_path, verified_run)["narrative"]["cites"] == ["C5", "C6"]
    monkeypatch.setattr("sys.stdin", io.StringIO("uncited"))
    assert main(["annotate", verified_run]) == 2
    assert "proofloop:" in capsys.readouterr().err
