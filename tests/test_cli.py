"""Smoke tests for the ProofLoop CLI scaffold."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

from proofloop.cli import SUBCOMMANDS, build_parser, main

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_help_lists_all_subcommands(capsys: pytest.CaptureFixture[str]) -> None:
    parser = build_parser()
    help_text = parser.format_help()
    for name, _desc in SUBCOMMANDS:
        assert name in help_text
    assert len(SUBCOMMANDS) == 9


ML_SPEC = {
    "kind": "ml",
    "hypothesis": "Threshold baseline accuracy",
    "criteria": [{"metric": "accuracy", "op": ">=", "value": 0.8}],
    "files": {"demos/ml/eval.csv": "eval", "demos/ml/predict.py": "code"},
    "ml": {"eval_csv": "demos/ml/eval.csv", "id_column": "id", "label_column": "label",
           "predictions_path": "demos/ml/out/predictions.csv", "prediction_column": "prediction",
           "metrics_path": "demos/ml/out/metrics.json", "metric": "accuracy"},
}


@pytest.fixture
def ml_project(tmp_path, monkeypatch):
    dest = tmp_path / "demos" / "ml"
    dest.mkdir(parents=True)
    for name in ("eval.csv", "predict.py"):
        shutil.copy(REPO_ROOT / "demos" / "ml" / name, dest / name)
    (tmp_path / "spec.json").write_text(json.dumps(ML_SPEC), encoding="utf-8")
    (tmp_path / "empty.json").write_text("{}", encoding="utf-8")
    (tmp_path / "list.json").write_text("[1]", encoding="utf-8")
    (tmp_path / "partial.json").write_text('{"kind": "ml", "hypothesis": "h", "criteria": []}', encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_cli_lock_run_claim_verify_loop(ml_project, capsys) -> None:
    assert main(["lock", "spec.json"]) == 0
    run_id = capsys.readouterr().out.strip()
    assert main(["run", "--", sys.executable, "demos/ml/predict.py"]) == 0
    assert "exit 0" in capsys.readouterr().out
    assert main(["claim", "--summary", "The model reaches 81% accuracy."]) == 0
    assert "accuracy" in capsys.readouterr().out
    assert main(["verify"]) == 0
    assert f"{run_id}: VERIFIED" in capsys.readouterr().out


def test_cli_run_explicit_run_id(ml_project, capsys) -> None:
    main(["lock", "spec.json"])
    run_id = capsys.readouterr().out.strip()
    assert main(["run", "--run-id", run_id, "--", sys.executable, "demos/ml/predict.py"]) == 0


@pytest.mark.parametrize("argv", [
    ["lock", "missing.json"],
    ["lock", "empty.json"],
    ["lock", "list.json"],
    ["lock", "partial.json"],
    ["run", "--", "python", "x.py"],
    ["claim", "--summary", "81% accuracy"],
    ["claim", "nope-run", "--summary", "81% accuracy"],
])
def test_cli_loop_user_errors_exit_2(ml_project, capsys, argv) -> None:
    code = main(argv)
    err = capsys.readouterr().err
    assert code == 2
    assert "Traceback" not in err


def test_cli_run_without_command_after_lock_exits_2(ml_project, capsys) -> None:
    main(["lock", "spec.json"])
    capsys.readouterr()
    assert main(["run"]) == 2
    assert "command" in capsys.readouterr().err
