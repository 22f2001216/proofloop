# Task 2.2 brief: ProofLoop MCP server

Read first: `docs/schema.md`, `docs/plan.md` (Task 2.2), and the existing modules `proofloop/lock.py` (`create_lock`), `proofloop/runner.py` (`run_cmd`), `proofloop/claims.py` (`submit_claim`), `proofloop/verify.py` (`verify`), `proofloop/checks.py` (`_result`), `proofloop/cli.py`, `pyproject.toml`, `plugin/.claude-plugin/plugin.json`, `plugin/hooks/hooks.json`, `tests/conftest.py`.

## Rules
- Do NOT modify any existing module in `proofloop/` or any existing test. The only existing files you may edit are `pyproject.toml` (entries named below) and, if the docs require it, `plugin/.claude-plugin/plugin.json`. If something else looks wrong, say so in your final message instead of changing it.
- Do not guess the MCP SDK API. Before coding, read the official `mcp` Python SDK README (https://github.com/modelcontextprotocol/python-sdk) and the Claude Code plugin docs on MCP servers (https://code.claude.com/docs/en/plugins-reference, MCP servers section: `.mcp.json` format and which variables such as `${CLAUDE_PLUGIN_ROOT}` / `${CLAUDE_PROJECT_DIR}` are expanded). Quote the import line and the `.mcp.json` format you used in your final message.
- LF line endings. Done means `python -m pytest -p no:asyncio -q` passes in full (currently 87 tests) with the mcp package installed, and the new tests other than the one marked below do not import `mcp`.

## Dependency
- Add to `pyproject.toml`: `[project.optional-dependencies] mcp = ["mcp>=X"]`, where X is the current major.minor from PyPI or the SDK README (look it up). Core `dependencies` stays empty.
- Add a console script: `proofloop-mcp = "proofloop.mcp_server:main"`.
- Install: `python -m pip install --user -e ".[mcp]" --no-build-isolation` (bare `pip` fails on this machine). If that fails, run `python -m pip install --user "mcp>=X"` and then the editable install.

## `proofloop/mcp_server.py`
Plain module-level functions (testable without the SDK), a `build_server()` that lazily imports the SDK and registers them, and `main()` that calls `build_server()` and runs it over stdio.

- `_root() -> Path`: the `PROOFLOOP_ROOT` env var if it is set, non-empty and free of `${` (an unexpanded placeholder); otherwise `Path.cwd()`.
- `proofloop_lock(kind: str, hypothesis: str, criteria: list[dict], files: dict[str, str], ml: dict | None = None, tests: dict | None = None) -> dict`: calls `create_lock(_root(), ..., source="mcp")` and returns `{"run_id": ..., "locked_files": sorted(lock["locked_files"])}`.
- `proofloop_run(run_id: str, argv: list[str]) -> dict`: calls `run_cmd(_root(), run_id, argv, [], source="mcp")` and returns the exec number and exit code (read runner.py for the real meta key names), plus the last 2000 chars of captured stdout and stderr if they are stored.
- `proofloop_submit_claim(run_id: str, summary: str, claims: list[dict] | None = None) -> dict`: calls `submit_claim(_root(), run_id, summary, claims, source="mcp")` and returns `{"run_id", "claims"}`.
- `proofloop_status(run_id: str | None = None) -> dict`: calls `verify(_root(), run_id, source="mcp")` and returns `{"run_id", "verdict", "failed": [titles of fail checks], "warnings": [titles of warn checks]}`. Use the human-readable title key from checks.py `_result`.
- Errors: let `ValueError` from the Phase 1 functions propagate (the SDK reports exceptions as tool errors). Don't catch broadly.
- Each tool function gets a docstring written for the calling agent, because it becomes the tool description. It should say what the tool does, where it sits in the protocol (lock BEFORE editing or running anything; run eval and tests only through proofloop_run; submit_claim with the exact final summary; status last), and the argument shapes with a short example. Copy the criteria and ml/tests shapes from schema.md (lock.json section); don't invent them.

## `plugin/.mcp.json`
It registers a server named `proofloop` that runs `proofloop-mcp` over stdio. Set env `PROOFLOOP_ROOT` to the project-dir variable only if the plugin docs say that variable is expanded in `.mcp.json`; otherwise leave env out and rely on the cwd fallback. If the docs say `.mcp.json` has to be referenced from `plugin.json`, add the reference there.

## `tests/test_mcp_server.py`
Use `monkeypatch.setenv("PROOFLOOP_ROOT", str(tmp_path))` and reuse the factories in `tests/conftest.py` where they fit. Cover:
1. `proofloop_lock` on a tests-kind project creates `.proofloop/runs/<id>/lock.json`, and the ledger's `run.locked` entry has `source == "mcp"`.
2. `proofloop_run` returns the exit code, and the exec meta.json exists.
3. `proofloop_submit_claim` writes claim.json with `source == "mcp"`.
4. `proofloop_status` returns verdict `VERIFIED` with empty `failed` after an honest run, and `EVIDENCE MISMATCH` with a non-empty `failed` after a locked test file is tampered with.
5. An unknown run id raises `ValueError`.
6. `_root()` ignores a `PROOFLOOP_ROOT` value containing `${`.
7. Marked with `pytest.importorskip("mcp")`: calls `build_server()` and checks that the four tool names are registered, using the listing API the README documents (if it is async, run it with `asyncio.run`).

## Smoke check (report the output)
Start `proofloop-mcp`, confirm it waits on stdin, and kill it after 2s. Don't run `claude mcp list` and don't install the plugin; I will do both.
