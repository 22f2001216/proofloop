"""Tests for proofloop capture (PostToolUse hook input, docs/schema.md section 7)."""

from __future__ import annotations

import hashlib
import io
import json

from proofloop import ledger
from proofloop.capture import capture
from proofloop.cli import main


def _lines(root):
    p = root / ".proofloop" / "ledger.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def _write_payload(root, path):
    # Shape from the Claude Code hooks docs: common fields + tool_name/tool_input/tool_response.
    return json.dumps({
        "session_id": "abc123", "cwd": str(root), "hook_event_name": "PostToolUse",
        "tool_name": "Write", "tool_input": {"file_path": str(path), "content": "x = 1\n"},
        "tool_response": {"filePath": str(path), "type": "create"}, "tool_use_id": "toolu_01",
    })


def test_write_payload_appends_one_file_changed(tmp_path):
    (tmp_path / ".proofloop").mkdir()
    f = tmp_path / "a.py"
    f.write_bytes(b"x = 1\n")
    assert capture(_write_payload(tmp_path, f), tmp_path) == 0
    [e] = _lines(tmp_path)
    assert (e["source"], e["event"]) == ("hook", "file.changed")
    assert e["payload"] == {"tool_name": "Write", "file_path": str(f),
                            "sha256_after": hashlib.sha256(b"x = 1\n").hexdigest()}
    assert ledger.verify_chain(tmp_path) == (True, None)


def test_missing_file_gives_null_sha(tmp_path):
    (tmp_path / ".proofloop").mkdir()
    capture(_write_payload(tmp_path, tmp_path / "gone.py"), tmp_path)
    assert _lines(tmp_path)[0]["payload"]["sha256_after"] is None


def test_bash_payload_appends_bash_executed(tmp_path):
    (tmp_path / ".proofloop").mkdir()
    payload = {"cwd": str(tmp_path), "tool_name": "Bash", "tool_input": {"command": "pytest -q"},
               "tool_response": {"stdout": "ok", "stderr": "", "interrupted": False}}
    assert capture(json.dumps(payload), tmp_path) == 0
    [e] = _lines(tmp_path)
    assert e["event"] == "bash.executed"
    assert e["payload"] == {"command": "pytest -q", "exit_code": None}


def test_malformed_stdin_exits_0_and_writes_nothing(tmp_path):
    (tmp_path / ".proofloop").mkdir()
    for bad in ("", "not json", "[1, 2]", json.dumps({"tool_name": "Read"})):
        assert capture(bad, tmp_path) == 0
    assert _lines(tmp_path) == []


def test_project_without_proofloop_dir_is_left_alone(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("x")
    assert capture(_write_payload(tmp_path, f), tmp_path) == 0
    assert not (tmp_path / ".proofloop").exists()


def test_cli_capture_reads_stdin(tmp_path, monkeypatch):
    (tmp_path / ".proofloop").mkdir()
    f = tmp_path / "a.py"
    f.write_text("x")
    monkeypatch.setattr("sys.stdin", io.StringIO(_write_payload(tmp_path, f)))
    monkeypatch.chdir(tmp_path)
    assert main(["capture"]) == 0
    assert len(_lines(tmp_path)) == 1
