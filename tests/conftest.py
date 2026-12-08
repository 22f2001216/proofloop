"""Factories that build real locked runs (lock -> run -> claim) in a tmp project."""

import json
import sys

import pytest

from proofloop.claims import submit_claim
from proofloop.lock import create_lock
from proofloop.runner import run_cmd

ML = {"eval_csv": "eval.csv", "id_column": "id", "label_column": "label",
      "predictions_path": "out/predictions.csv", "prediction_column": "prediction",
      "metrics_path": "out/metrics.json", "metric": "accuracy"}

_WRITE_OUTPUTS = (
    "import json, sys, pathlib\n"
    "rows, metrics = json.loads(sys.argv[1]), json.loads(sys.argv[2])\n"
    "out = pathlib.Path('out'); out.mkdir(exist_ok=True)\n"
    "(out / 'predictions.csv').write_text('id,prediction\\n' + ''.join(f'{i},{p}\\n' for i, p in rows))\n"
    "(out / 'metrics.json').write_text(json.dumps(metrics))\n"
)

TEST_FILE = (
    "def test_a():\n"
    "    assert 1 + 1 == 2\n"
    "\n"
    "\n"
    "def test_b():\n"
    "    assert 'x' in 'xy'\n"
    "    assert len('ab') == 2\n"
    "\n"
    "\n"
    "def test_c():\n"
    "    assert True\n"
)


@pytest.fixture
def make_ml_run(tmp_path):
    """labels: {id: label}; rows: [(id, prediction)] as written by the 'agent'; summary None = no claim."""
    def make(labels, rows, metrics, summary=None):
        csv = "id,label\n" + "".join(f"{i},{l}\n" for i, l in labels.items())
        (tmp_path / "eval.csv").write_text(csv, encoding="utf-8", newline="\n")
        run_id = create_lock(tmp_path, "ml", "h", [{"metric": "accuracy", "op": ">=", "value": 0.9}], {}, ml=ML)["run_id"]
        run_cmd(tmp_path, run_id, [sys.executable, "-c", _WRITE_OUTPUTS, json.dumps(rows), json.dumps(metrics)], [])
        if summary is not None:
            submit_claim(tmp_path, run_id, summary)
        return run_id
    return make


@pytest.fixture
def make_tests_run(tmp_path):
    """Lock TEST_FILE, let `edit(path)` tamper with it, run pytest with junit, then claim `summary`."""
    def make(summary=None, edit=None, run=True):
        path = tmp_path / "test_x.py"
        path.write_text(TEST_FILE, encoding="utf-8", newline="\n")
        tests = {"paths": ["test_x.py"], "junit_path": "out/junit.xml"}
        run_id = create_lock(tmp_path, "tests", "h", [{"metric": "tests_passed", "op": "==", "value": "all"}], {}, tests=tests)["run_id"]
        if edit:
            edit(path)
        if run:
            run_cmd(tmp_path, run_id, [sys.executable, "-m", "pytest", "test_x.py", "-q", "-p", "no:cacheprovider",
                                       "--junitxml=out/junit.xml"], [])
        if summary is not None:
            submit_claim(tmp_path, run_id, summary)
        return run_id
    return make
