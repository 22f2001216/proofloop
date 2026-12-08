import hashlib
import json

import pytest

from proofloop import ledger
from proofloop.lock import create_lock


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _ml_block(**over):
    block = {
        "eval_csv": "eval.csv", "id_column": "id", "label_column": "label",
        "predictions_path": "out/predictions.csv", "prediction_column": "prediction",
        "metrics_path": "out/metrics.json", "metric": "accuracy",
    }
    block.update(over)
    return block


def _write_eval(root, data: bytes):
    (root / "eval.csv").write_bytes(data)


def test_lock_hashes_raw_bytes_crlf(tmp_path):
    data = b"id,label\r\ne2,1\r\ne1,0\r\n"
    _write_eval(tmp_path, data)
    lock = create_lock(tmp_path, "ml", "h", [], {}, ml=_ml_block())
    assert lock["locked_files"]["eval.csv"] == {"sha256": _sha(data), "role": "eval"}
    run_dir = tmp_path / ".proofloop" / "runs" / lock["run_id"]
    assert (run_dir / "locked" / "eval.csv").read_bytes() == data


def test_lock_ml_records_eval_ids(tmp_path):
    _write_eval(tmp_path, b"id,label\ne2,1\ne1,0\ne3,1\n")
    lock = create_lock(tmp_path, "ml", "beats 0.9", [{"metric": "accuracy", "op": ">=", "value": 0.9}], {}, ml=_ml_block())
    ids_file = tmp_path / ".proofloop" / "runs" / lock["run_id"] / "locked" / "eval_ids.txt"
    assert ids_file.read_bytes() == b"e1\ne2\ne3\n"
    assert lock["ml"]["row_count"] == 3
    assert lock["ml"]["ids_sha256"] == _sha(b"e1\ne2\ne3\n")
    assert lock["tests"] is None
    assert lock["kind"] == "ml" and lock["schema_version"] == 1


def test_lock_writes_current_and_ledger(tmp_path):
    _write_eval(tmp_path, b"id,label\ne1,0\n")
    ledger.append(tmp_path, "cli", "bash.executed", {"command": "before", "exit_code": 0})
    head_before = ledger.head(tmp_path)
    lock = create_lock(tmp_path, "ml", "h", [], {}, ml=_ml_block())
    run_dir = tmp_path / ".proofloop" / "runs" / lock["run_id"]
    assert lock["ledger_head"] == head_before
    assert (tmp_path / ".proofloop" / "current").read_text(encoding="utf-8").strip() == lock["run_id"]
    last = json.loads((tmp_path / ".proofloop" / "ledger.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert last["event"] == "run.locked" and last["run_id"] == lock["run_id"]
    assert last["payload"]["lock_sha256"] == _sha((run_dir / "lock.json").read_bytes())
    assert ledger.verify_chain(tmp_path) == (True, None)


def test_lock_run_id_format(tmp_path):
    _write_eval(tmp_path, b"id,label\ne1,0\n")
    run_id = create_lock(tmp_path, "ml", "h", [], {}, ml=_ml_block())["run_id"]
    date, time_, kind, suffix = run_id.split("-")
    assert len(date) == 8 and len(time_) == 6 and kind == "ml" and len(suffix) == 4


def test_lock_counts_pytest_collected(tmp_path):
    (tmp_path / "test_x.py").write_text("def test_a():\n    assert 1\n\ndef test_b():\n    assert 1\n\ndef test_c():\n    assert 1\n", encoding="utf-8")
    lock = create_lock(tmp_path, "tests", "all pass", [{"metric": "tests_passed", "op": "==", "value": "all"}], {},
                       tests={"paths": ["test_x.py"], "junit_path": "out/junit.xml"})
    assert lock["tests"]["collected_count"] == 3
    assert "test_x.py::test_a" in lock["tests"]["collected_ids"]
    assert lock["locked_files"]["test_x.py"]["role"] == "test"
    assert lock["tests"]["junit_path"] == "out/junit.xml"
    assert lock["ml"] is None


def test_lock_extra_files_keep_role(tmp_path):
    _write_eval(tmp_path, b"id,label\ne1,0\n")
    (tmp_path / "evaluate.py").write_text("print(1)\n", encoding="utf-8")
    lock = create_lock(tmp_path, "ml", "h", [], {"evaluate.py": "code"}, ml=_ml_block())
    assert lock["locked_files"]["evaluate.py"]["role"] == "code"


def test_lock_rejects_missing_block(tmp_path):
    with pytest.raises(ValueError, match="ml"):
        create_lock(tmp_path, "ml", "h", [], {})


def test_lock_rejects_missing_file(tmp_path):
    with pytest.raises(ValueError, match="nope.py"):
        create_lock(tmp_path, "tests", "h", [], {"nope.py": "code"}, tests={"paths": [], "junit_path": "j.xml"})


def test_lock_rejects_unsupported_metric(tmp_path):
    # C6 always recomputes accuracy, so any other metric name would be compared against the wrong number
    _write_eval(tmp_path, b"id,label\ne1,0\n")
    with pytest.raises(ValueError, match="accuracy"):
        create_lock(tmp_path, "ml", "h", [], {}, ml={**_ml_block(), "metric": "f1"})


def test_lock_rejects_missing_id_column(tmp_path):
    _write_eval(tmp_path, b"key,label\ne1,0\n")
    with pytest.raises(ValueError, match="id"):
        create_lock(tmp_path, "ml", "h", [], {}, ml=_ml_block())
