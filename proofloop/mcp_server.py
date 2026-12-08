"""MCP server exposing ProofLoop's lock, run, claim, and verify workflow over stdio."""

import os
from pathlib import Path

from proofloop.claims import submit_claim
from proofloop.lock import create_lock
from proofloop.runner import run_cmd
from proofloop.verify import verify

_STREAM_TAIL = 2000


def _root() -> Path:
    val = os.environ.get("PROOFLOOP_ROOT", "").strip()
    if val and "${" not in val:
        return Path(val)
    return Path.cwd()


def proofloop_lock(
    kind: str,
    hypothesis: str,
    criteria: list[dict],
    files: dict[str, str],
    ml: dict | None = None,
    tests: dict | None = None,
) -> dict:
    """Lock hypothesis, success criteria, and eval/test file hashes before editing or running anything.

    Protocol order (step 1 of 4):
      1. Call `proofloop_lock` BEFORE editing any file or running any eval/test command.
      2. Run eval and test commands ONLY through `proofloop_run`.
      3. Call `proofloop_submit_claim` with your exact final summary.
      4. Call `proofloop_status` last to get the deterministic verdict.

    Arguments:
      kind: "ml" or "tests".
      hypothesis: Free-text statement of the goal/hypothesis.
      criteria: List of {"metric": str, "op": ">=" | ">" | "<=" | "<" | "==", "value": number | "all"}.
      files: Mapping of POSIX relative path -> role ("test", "eval", "code", or "other").
      ml: Required when kind == "ml" (else null). Keys: eval_csv, id_column, label_column,
          predictions_path, prediction_column, metrics_path, metric (only "accuracy" in MVP).
      tests: Required when kind == "tests" (else null). Keys: paths (list[str]), junit_path (str).

    Example (ml):
      kind="ml", hypothesis="Classifier reaches >= 0.90 accuracy",
      criteria=[{"metric": "accuracy", "op": ">=", "value": 0.90}],
      files={"demos/ml/eval.csv": "eval", "demos/ml/evaluate.py": "code"},
      ml={"eval_csv": "demos/ml/eval.csv", "id_column": "id", "label_column": "label",
          "predictions_path": "demos/ml/out/predictions.csv", "prediction_column": "prediction",
          "metrics_path": "demos/ml/out/metrics.json", "metric": "accuracy"}

    Example (tests):
      kind="tests", hypothesis="All duration parser tests pass",
      criteria=[{"metric": "tests_passed", "op": "==", "value": "all"}],
      files={"demos/tests/parse_duration.py": "code"},
      tests={"paths": ["demos/tests/test_parse_duration.py"], "junit_path": "demos/tests/out/junit.xml"}
    """
    lock = create_lock(_root(), kind, hypothesis, criteria, files, ml=ml, tests=tests, source="mcp")
    return {"run_id": lock["run_id"], "locked_files": sorted(lock["locked_files"])}


def proofloop_run(run_id: str, argv: list[str]) -> dict:
    """Execute an eval or test command for a locked run and capture stdout, stderr, exit code, and artifacts.

    Protocol order (step 2 of 4):
      1. Call `proofloop_lock` first before editing or running anything.
      2. Run eval and test commands ONLY through `proofloop_run` (not bare shell), so artifacts
         (ml predictions/metrics or tests junit XML) are hashed and recorded in the ledger.
      3. Call `proofloop_submit_claim` with your exact final summary.
      4. Call `proofloop_status` last.

    Arguments:
      run_id: Run identifier returned by `proofloop_lock`.
      argv: Command and arguments as a list of strings (no shell expansion).

    Example:
      run_id="20261209-101500-tests-a3f9",
      argv=["python", "-m", "pytest", "demos/tests/test_parse_duration.py", "--junitxml=demos/tests/out/junit.xml"]
    """
    root = _root()
    meta = run_cmd(root, run_id, argv, [], source="mcp")
    exec_dir = root / ".proofloop" / "runs" / run_id / "exec" / str(meta["n"])
    result: dict = {"n": meta["n"], "exit_code": meta["exit_code"]}
    for stream in ("stdout", "stderr"):
        path = exec_dir / f"{stream}.txt"
        if path.is_file():
            result[stream] = path.read_text(encoding="utf-8", errors="replace")[-_STREAM_TAIL:]
    return result


def proofloop_submit_claim(run_id: str, summary: str, claims: list[dict] | None = None) -> dict:
    """Submit the exact final summary verbatim so ProofLoop can extract and check claims against evidence.

    Protocol order (step 3 of 4):
      1. `proofloop_lock` before editing or running anything.
      2. `proofloop_run` for all eval and test executions.
      3. Call `proofloop_submit_claim` with the exact final summary you intend to report.
      4. Call `proofloop_status` last.

    Arguments:
      run_id: Run identifier returned by `proofloop_lock`.
      summary: Exact final summary text, stored verbatim.
      claims: Optional list of structured claims, each {"kind": "metric" | "tests_pass",
              "name": str, "value": number | "all" | int}. Regex claims are also extracted from summary.

    Example:
      run_id="20261209-101500-ml-a3f9",
      summary="Classifier now reaches 94% accuracy on the eval set.",
      claims=[{"kind": "metric", "name": "accuracy", "value": 0.94}]
    """
    claim = submit_claim(_root(), run_id, summary, claims, source="mcp")
    return {"run_id": claim["run_id"], "claims": claim["claims"]}


def proofloop_status(run_id: str | None = None) -> dict:
    """Run deterministic checks C1-C8 for a run and return the verdict plus any failed or warning check titles.

    Protocol order (step 4 of 4 — call LAST):
      1. `proofloop_lock` before editing or running anything.
      2. `proofloop_run` for all eval and test executions.
      3. `proofloop_submit_claim` with the exact final summary.
      4. Call `proofloop_status` last to verify the claim against locked evidence.

    Arguments:
      run_id: Run identifier returned by `proofloop_lock` (optional; defaults to .proofloop/current).

    Example:
      run_id="20261209-101500-ml-a3f9"
    """
    report = verify(_root(), run_id, source="mcp")
    return {
        "run_id": report["run_id"],
        "verdict": report["verdict"],
        "failed": [c["title"] for c in report["checks"] if c["status"] == "fail"],
        "warnings": [c["title"] for c in report["checks"] if c["status"] == "warn"],
    }


def build_server():
    """Build and configure the ProofLoop MCP server with all four tools registered."""
    from mcp.server import MCPServer

    server = MCPServer("proofloop")
    for fn in (proofloop_lock, proofloop_run, proofloop_submit_claim, proofloop_status):
        server.add_tool(fn)
    return server


def main() -> None:
    """Run the ProofLoop MCP server over stdio."""
    build_server().run(transport="stdio")
