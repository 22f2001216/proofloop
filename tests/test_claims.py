import hashlib
import json

import pytest

from proofloop.claims import extract_claims, submit_claim
from proofloop.lock import create_lock


def _kv(claims):
    return [(c["kind"], c["name"], c["value"]) for c in claims]


@pytest.mark.parametrize("text,expected", [
    ("94% accuracy", [("metric", "accuracy", 0.94)]),
    ("reached 81.5% acc on eval", [("metric", "accuracy", 0.815)]),
    ("F1 of 88%", [("metric", "f1", 0.88)]),
    ("accuracy: 90 %", [("metric", "accuracy", 0.9)]),
    ("all 12 tests pass", [("tests_pass", "tests", 12)]),
    ("All tests passed.", [("tests_pass", "tests", "all")]),
    ("12/12 tests green", [("tests_pass", "tests", 12)]),
    ("looks good", []),
    ("beating the 90% target", []),
])
def test_extract_claims(text, expected):
    assert _kv(extract_claims(text)) == expected


def test_extract_claims_spans_and_order():
    s = "Done! The classifier now reaches 94% accuracy on the eval set, beating the 90% target. All tests pass."
    claims = extract_claims(s)
    assert _kv(claims) == [("metric", "accuracy", 0.94), ("tests_pass", "tests", "all")]
    a, b = claims[0]["span"]
    assert s[a:b] == "94% accuracy"
    assert all(c["origin"] == "regex" for c in claims)


def test_extract_claims_dedupes():
    assert len(extract_claims("94% accuracy, yes 94% accuracy")) == 1


@pytest.fixture
def run_id(tmp_path):
    (tmp_path / "eval.csv").write_bytes(b"id,label\ne1,0\n")
    ml = {"eval_csv": "eval.csv", "id_column": "id", "label_column": "label",
          "predictions_path": "p.csv", "prediction_column": "prediction", "metrics_path": "m.json", "metric": "accuracy"}
    return create_lock(tmp_path, "ml", "h", [], {}, ml=ml)["run_id"]


def test_submit_claim_unknown_run(tmp_path):
    with pytest.raises(ValueError, match="nope"):
        submit_claim(tmp_path, "nope", "94% accuracy")


def test_submit_claim_merges_and_logs(tmp_path, run_id):
    summary = "Model hits 94% accuracy."
    agent = [{"kind": "metric", "name": "accuracy", "value": 0.94},
             {"kind": "metric", "name": "f1", "value": 0.9}]
    claim = submit_claim(tmp_path, run_id, summary, agent, source="mcp")
    path = tmp_path / ".proofloop" / "runs" / run_id / "claim.json"
    assert json.loads(path.read_text(encoding="utf-8")) == claim
    assert claim["source"] == "mcp" and claim["summary"] == summary and claim["run_id"] == run_id
    assert [(c["name"], c["origin"], c["span"] is None) for c in claim["claims"]] == [
        ("accuracy", "regex", False), ("f1", "agent", True)]
    last = json.loads((tmp_path / ".proofloop" / "ledger.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert last["event"] == "claim.submitted" and last["run_id"] == run_id
    assert last["payload"]["claim_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
