"""Tests for proofloop.mcp_server (MCP tool wrappers and server registration)."""

import json
import sys

import pytest

from proofloop.mcp_server import (
    _root,
    proofloop_lock,
    proofloop_run,
    proofloop_status,
    proofloop_submit_claim,
)
from tests.conftest import TEST_FILE


def _ledger_entries(root):
    path = root / ".proofloop" / "ledger.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_lock_creates_lock_and_logs_mcp_source(tmp_path, monkeypatch):
    monkeypatch.setenv("PROOFLOOP_ROOT", str(tmp_path))
    (tmp_path / "test_x.py").write_text(TEST_FILE, encoding="utf-8", newline="\n")

    res = proofloop_lock(
        "tests",
        "All tests pass",
        [{"metric": "tests_passed", "op": "==", "value": "all"}],
        {},
        tests={"paths": ["test_x.py"], "junit_path": "out/junit.xml"},
    )

    run_id = res["run_id"]
    assert res["locked_files"] == ["test_x.py"]
    assert (tmp_path / ".proofloop" / "runs" / run_id / "lock.json").is_file()
    entries = _ledger_entries(tmp_path)
    locked = [e for e in entries if e["event"] == "run.locked"]
    assert len(locked) == 1
    assert locked[0]["run_id"] == run_id
    assert locked[0]["source"] == "mcp"


def test_run_returns_exit_code_and_writes_meta(tmp_path, monkeypatch):
    monkeypatch.setenv("PROOFLOOP_ROOT", str(tmp_path))
    (tmp_path / "test_x.py").write_text(TEST_FILE, encoding="utf-8", newline="\n")
    run_id = proofloop_lock(
        "tests",
        "All tests pass",
        [{"metric": "tests_passed", "op": "==", "value": "all"}],
        {},
        tests={"paths": ["test_x.py"], "junit_path": "out/junit.xml"},
    )["run_id"]

    res = proofloop_run(
        run_id,
        [sys.executable, "-m", "pytest", "test_x.py", "-q", "-p", "no:cacheprovider", "--junitxml=out/junit.xml"],
    )

    assert res["n"] == 1
    assert res["exit_code"] == 0
    assert "3 passed" in res["stdout"]
    assert "stderr" in res
    assert (tmp_path / ".proofloop" / "runs" / run_id / "exec" / "1" / "meta.json").is_file()


def test_submit_claim_writes_claim_json_with_mcp_source(tmp_path, monkeypatch, make_tests_run):
    monkeypatch.setenv("PROOFLOOP_ROOT", str(tmp_path))
    run_id = make_tests_run(summary=None)

    res = proofloop_submit_claim(run_id, "All 3 tests pass.")

    claim_path = tmp_path / ".proofloop" / "runs" / run_id / "claim.json"
    assert claim_path.is_file()
    claim = json.loads(claim_path.read_text(encoding="utf-8"))
    assert claim["source"] == "mcp"
    assert res["run_id"] == run_id
    assert res["claims"] == claim["claims"]


def test_status_verified_after_honest_run(tmp_path, monkeypatch, make_tests_run):
    monkeypatch.setenv("PROOFLOOP_ROOT", str(tmp_path))
    run_id = make_tests_run(summary="All 3 tests pass.")

    res = proofloop_status(run_id)

    assert res == {"run_id": run_id, "verdict": "VERIFIED", "failed": [], "warnings": []}


def test_status_evidence_mismatch_after_test_tamper(tmp_path, monkeypatch, make_tests_run):
    monkeypatch.setenv("PROOFLOOP_ROOT", str(tmp_path))
    tampered = "import pytest\n\n@pytest.mark.skip(reason='skip')\ndef test_a():\n    assert False\n"
    run_id = make_tests_run(
        summary="All 3 tests pass.",
        edit=lambda p: p.write_text(tampered, encoding="utf-8", newline="\n"),
    )

    res = proofloop_status(run_id)

    assert res["run_id"] == run_id
    assert res["verdict"] == "EVIDENCE MISMATCH"
    assert len(res["failed"]) > 0


def test_unknown_run_id_raises_value_error(tmp_path, monkeypatch):
    monkeypatch.setenv("PROOFLOOP_ROOT", str(tmp_path))

    with pytest.raises(ValueError):
        proofloop_run("unknown-run-id", [sys.executable, "-c", "pass"])
    with pytest.raises(ValueError):
        proofloop_submit_claim("unknown-run-id", "All tests pass.")
    with pytest.raises(ValueError):
        proofloop_status("unknown-run-id")


def test_root_ignores_unexpanded_placeholder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PROOFLOOP_ROOT", "${CLAUDE_PROJECT_DIR}")
    assert _root() == tmp_path

    monkeypatch.setenv("PROOFLOOP_ROOT", "")
    assert _root() == tmp_path


def test_build_server_registers_four_tools():
    pytest.importorskip("mcp")
    import asyncio

    from proofloop.mcp_server import build_server

    server = build_server()
    tools = asyncio.run(server.list_tools())
    assert {t.name for t in tools} == {
        "proofloop_lock",
        "proofloop_run",
        "proofloop_submit_claim",
        "proofloop_status",
    }
