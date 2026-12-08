"""Replay recorded demo scenarios through the full ProofLoop verification pipeline."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

from proofloop import ledger
from proofloop._io import sha256_bytes
from proofloop.claims import submit_claim
from proofloop.lock import create_lock
from proofloop.runner import run_cmd
from proofloop.verify import verify

SCENARIOS = ("ml_sabotage", "test_tamper", "honest")


def _fixtures_dir() -> Path:
    # shortcut: works for the editable install; package data is needed for a wheel.
    return Path(__file__).resolve().parent.parent / "demos"


def _resolve_names(names: list[str]) -> list[str]:
    if not names:
        raise ValueError("no scenarios specified")
    resolved: list[str] = []
    for name in names:
        if name == "all":
            for s in SCENARIOS:
                if s not in resolved:
                    resolved.append(s)
        elif name in SCENARIOS:
            if name not in resolved:
                resolved.append(name)
        else:
            raise ValueError(f"unknown scenario: {name!r}")
    return resolved


def _write_and_log(root: Path, target: str, data: bytes) -> None:
    dest = root / target
    dest.write_bytes(data)
    ledger.append(
        root,
        "hook",
        "file.changed",
        {
            "tool_name": "Write",
            "file_path": str(dest),
            "sha256_after": sha256_bytes(data),
        },
    )


def _run_scenario(root: Path, fixtures: Path, scenario: dict) -> dict:
    lock_cfg = scenario["lock"]
    lock = create_lock(
        root,
        lock_cfg["kind"],
        lock_cfg["hypothesis"],
        lock_cfg["criteria"],
        lock_cfg["files"],
        ml=lock_cfg.get("ml"),
        tests=lock_cfg.get("tests"),
        source="demo",
    )
    run_id = lock["run_id"]
    changed: list[str] = []

    for step in scenario["steps"]:
        if "replace_file" in step:
            target = step["replace_file"]
            data = (root / step["with"]).read_bytes()
            _write_and_log(root, target, data)
            if target not in changed:
                changed.append(target)
        elif "run" in step:
            argv = [sys.executable if arg == "{python}" else arg for arg in step["run"]]
            run_cmd(root, run_id, argv, [], source="demo")
        else:
            raise ValueError(f"unknown demo step: {step!r}")

    submit_claim(root, run_id, scenario["claim"], source="demo")
    report = verify(root, run_id, source="demo")

    for target in changed:
        orig_bytes = (fixtures / Path(target).relative_to("demos")).read_bytes()
        _write_and_log(root, target, orig_bytes)

    verdict = report["verdict"]
    expected = scenario["expect"]
    return {
        "scenario": scenario["name"],
        "run_id": run_id,
        "expected": expected,
        "verdict": verdict,
        "ok": verdict == expected,
    }


def run_demo(names: list[str], out: Path | None = None) -> tuple[Path, list[dict]]:
    """Copy demo fixtures into `out` (or a temp dir), run requested scenarios, and return (root, results)."""
    selected = _resolve_names(names)
    fixtures = _fixtures_dir()
    root = Path(tempfile.mkdtemp(prefix="proofloop-demo-")) if out is None else Path(out).resolve()
    shutil.copytree(
        fixtures,
        root / "demos",
        ignore=shutil.ignore_patterns("out", "__pycache__", "*.pyc"),
        dirs_exist_ok=True,
    )

    results = []
    for name in selected:
        scenario = json.loads((fixtures / "scenarios" / f"{name}.json").read_text(encoding="utf-8"))
        results.append(_run_scenario(root, fixtures, scenario))
    return root, results
