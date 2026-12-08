import hashlib
import json
import sys

import pytest

from proofloop.lock import create_lock
from proofloop.runner import run_cmd


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


@pytest.fixture
def run_id(tmp_path):
    (tmp_path / "eval.csv").write_bytes(b"id,label\ne1,0\n")
    ml = {"eval_csv": "eval.csv", "id_column": "id", "label_column": "label",
          "predictions_path": "out/predictions.csv", "prediction_column": "prediction",
          "metrics_path": "out/metrics.json", "metric": "accuracy"}
    return create_lock(tmp_path, "ml", "h", [], {}, ml=ml)["run_id"]


def _ledger(root):
    return [json.loads(l) for l in (root / ".proofloop" / "ledger.jsonl").read_text(encoding="utf-8").splitlines()]


def test_run_cmd_captures_exit_code(tmp_path, run_id):
    meta = run_cmd(tmp_path, run_id, [sys.executable, "-c", "import sys; print('hi'); sys.exit(3)"], [])
    exec_dir = tmp_path / ".proofloop" / "runs" / run_id / "exec" / "1"
    assert meta["exit_code"] == 3 and meta["n"] == 1
    assert b"hi" in (exec_dir / "stdout.txt").read_bytes()
    assert meta["stdout_sha256"] == _sha((exec_dir / "stdout.txt").read_bytes())
    last = _ledger(tmp_path)[-1]
    assert last["event"] == "exec.completed" and last["run_id"] == run_id
    assert last["payload"] == {"n": 1, "exit_code": 3, "meta_sha256": _sha((exec_dir / "meta.json").read_bytes())}


def test_run_cmd_copies_artifacts_and_auto_declares(tmp_path, run_id):
    script = "import pathlib; p=pathlib.Path('out'); p.mkdir(); (p/'metrics.json').write_text('{}'); (p/'x.txt').write_text('x')"
    meta = run_cmd(tmp_path, run_id, [sys.executable, "-c", script], ["out/x.txt"])
    art = tmp_path / ".proofloop" / "runs" / run_id / "exec" / "1" / "artifacts"
    assert meta["artifacts"]["out/x.txt"] == _sha(b"x")
    assert meta["artifacts"]["out/metrics.json"] == _sha(b"{}")
    assert meta["artifacts"]["out/predictions.csv"] is None
    assert (art / "out" / "x.txt").read_bytes() == b"x"


def test_run_cmd_numbers_execs(tmp_path, run_id):
    run_cmd(tmp_path, run_id, [sys.executable, "-c", "pass"], [])
    assert run_cmd(tmp_path, run_id, [sys.executable, "-c", "pass"], [])["n"] == 2


def test_run_cmd_attributes_to_given_run(tmp_path, run_id):
    (tmp_path / ".proofloop" / "current").write_text("other-run\n", encoding="utf-8")
    run_cmd(tmp_path, run_id, [sys.executable, "-c", "pass"], [])
    assert _ledger(tmp_path)[-1]["run_id"] == run_id


def test_run_cmd_unknown_run(tmp_path):
    with pytest.raises(ValueError, match="nope"):
        run_cmd(tmp_path, "nope", [sys.executable, "-c", "pass"], [])


def test_run_cmd_missing_executable(tmp_path, run_id):
    meta = run_cmd(tmp_path, run_id, ["definitely-not-a-real-binary-xyz"], [])
    assert meta["exit_code"] == 127
    stderr = (tmp_path / ".proofloop" / "runs" / run_id / "exec" / "1" / "stderr.txt").read_text(encoding="utf-8")
    assert "definitely-not-a-real-binary-xyz" in stderr
