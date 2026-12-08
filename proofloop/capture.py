"""PostToolUse hook input -> ledger event (docs/schema.md section 7). Never fails the agent's tool call."""

from __future__ import annotations

import json
from pathlib import Path

from proofloop import ledger
from proofloop._io import sha256_bytes

FILE_TOOLS = ("Edit", "Write", "MultiEdit")


def _exit_code(resp):
    # Current Bash tool_response has stdout/stderr/interrupted but no exit code; keep it if one appears.
    if isinstance(resp, dict):
        for key in ("exit_code", "exitCode", "returncode"):
            if isinstance(resp.get(key), int):
                return resp[key]
    return None


def capture(text: str, default_root: Path) -> int:
    """Append file.changed / bash.executed for one hook payload. Always returns 0."""
    try:
        data = json.loads(text)
        if not isinstance(data, dict):
            return 0
        root = Path(data.get("cwd") or default_root)
        if not (root / ".proofloop").is_dir():
            return 0  # project not using ProofLoop: don't create a ledger in it
        tool = data.get("tool_name")
        inp = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
        if tool in FILE_TOOLS and inp.get("file_path"):
            fp = Path(inp["file_path"])
            if not fp.is_absolute():
                fp = root / fp
            sha = sha256_bytes(fp.read_bytes()) if fp.is_file() else None
            ledger.append(root, "hook", "file.changed",
                          {"tool_name": tool, "file_path": inp["file_path"], "sha256_after": sha})
        elif tool == "Bash" and inp.get("command"):
            ledger.append(root, "hook", "bash.executed",
                          {"command": inp["command"], "exit_code": _exit_code(data.get("tool_response"))})
    except Exception:  # a capture bug must never break the agent's session
        pass
    return 0
