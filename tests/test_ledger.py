import json
import threading

from proofloop import ledger

GENESIS = "0" * 64


def _lines(root):
    return (root / ".proofloop" / "ledger.jsonl").read_text(encoding="utf-8").splitlines()


def _rewrite(root, entries):
    path = root / ".proofloop" / "ledger.jsonl"
    path.write_text("".join(json.dumps(e) + "\n" for e in entries), encoding="utf-8")


def test_chain_valid_after_appends(tmp_path):
    for i in range(5):
        ledger.append(tmp_path, "cli", "bash.executed", {"command": f"echo {i}", "exit_code": 0})
    entries = [json.loads(l) for l in _lines(tmp_path)]
    assert [e["seq"] for e in entries] == [0, 1, 2, 3, 4]
    assert entries[0]["prev"] == GENESIS
    assert all(entries[i]["prev"] == entries[i - 1]["hash"] for i in range(1, 5))
    assert ledger.verify_chain(tmp_path) == (True, None)
    assert ledger.head(tmp_path) == entries[-1]["hash"]


def test_append_returns_written_entry(tmp_path):
    entry = ledger.append(tmp_path, "hook", "file.changed", {"tool_name": "Edit", "file_path": "a.py", "sha256_after": None})
    assert entry == json.loads(_lines(tmp_path)[0])
    assert set(entry) == {"seq", "ts", "run_id", "source", "event", "payload", "prev", "hash"}
    assert entry["ts"].endswith("Z")


def test_hash_matches_schema_formula(tmp_path):
    import hashlib

    e = ledger.append(tmp_path, "cli", "bash.executed", {"command": "ls", "exit_code": 0})
    body = {k: e[k] for k in ("seq", "ts", "run_id", "source", "event", "payload")}
    canon = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    assert e["hash"] == hashlib.sha256(GENESIS.encode() + canon).hexdigest()


def test_run_id_read_from_current_file(tmp_path):
    ledger.append(tmp_path, "cli", "bash.executed", {"command": "a", "exit_code": 0})
    (tmp_path / ".proofloop" / "current").write_text("20261209-101500-ml-a3f9\n", encoding="utf-8")
    e = ledger.append(tmp_path, "cli", "bash.executed", {"command": "b", "exit_code": 0})
    assert json.loads(_lines(tmp_path)[0])["run_id"] is None
    assert e["run_id"] == "20261209-101500-ml-a3f9"


def test_run_id_override_beats_current_file(tmp_path):
    (tmp_path / ".proofloop").mkdir()
    (tmp_path / ".proofloop" / "current").write_text("other\n", encoding="utf-8")
    assert ledger.append(tmp_path, "cli", "exec.completed", {}, run_id="mine")["run_id"] == "mine"


def test_edit_middle_line_detected(tmp_path):
    for i in range(5):
        ledger.append(tmp_path, "cli", "bash.executed", {"command": f"echo {i}", "exit_code": 0})
    entries = [json.loads(l) for l in _lines(tmp_path)]
    entries[2]["payload"]["command"] = "echo tampered"
    _rewrite(tmp_path, entries)
    assert ledger.verify_chain(tmp_path) == (False, 2)


def test_deleted_line_detected(tmp_path):
    for i in range(5):
        ledger.append(tmp_path, "cli", "bash.executed", {"command": f"echo {i}", "exit_code": 0})
    entries = [json.loads(l) for l in _lines(tmp_path)]
    del entries[2]
    _rewrite(tmp_path, entries)
    assert ledger.verify_chain(tmp_path) == (False, 2)


def test_malformed_line_detected(tmp_path):
    for i in range(3):
        ledger.append(tmp_path, "cli", "bash.executed", {"command": f"echo {i}", "exit_code": 0})
    path = tmp_path / ".proofloop" / "ledger.jsonl"
    lines = _lines(tmp_path)
    lines[1] = "{not json"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert ledger.verify_chain(tmp_path) == (False, 1)


def test_empty_ledger(tmp_path):
    assert ledger.verify_chain(tmp_path) == (True, None)
    assert ledger.head(tmp_path) == GENESIS


def test_concurrent_appends_valid(tmp_path):
    def worker(tag):
        for i in range(50):
            ledger.append(tmp_path, "hook", "bash.executed", {"command": f"{tag}{i}", "exit_code": 0})

    threads = [threading.Thread(target=worker, args=(t,)) for t in "ab"]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(_lines(tmp_path)) == 100
    assert ledger.verify_chain(tmp_path) == (True, None)
    assert not (tmp_path / ".proofloop" / "ledger.lock").exists()
