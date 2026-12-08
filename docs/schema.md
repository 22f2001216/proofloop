# ProofLoop Data Contract (schema v1)

Every file ProofLoop writes, its exact shape, and one filled example. Both Claude and Antigravity build against this file. If code and this file disagree, this file wins; change it first, then the code.

Conventions:
- All paths inside JSON are POSIX-style (`/`), relative to the watched project root.
- Timestamps: ISO 8601 UTC with `Z`, second precision: `2026-12-09T10:15:02Z`.
- Hashes: lowercase hex sha256 of **raw file bytes** (no newline normalisation).
- Canonical JSON (used for hashing): `json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")`.
- `schema_version` is `1` in every top-level object.
- Run id: `YYYYMMDD-HHMMSS-<kind>-<4 hex>`, e.g. `20261209-101500-ml-a3f9`.

## Directory layout

```
<project>/.proofloop/
  ledger.jsonl                 one JSON object per line, hash-chained, append-only
  ledger.lock                  lockfile held during an append (Task 1.1)
  current                      plain text: run_id of the active run (hooks attribute events to it)
  runs/
    index.json                 written by `proofloop serve` / `verify`
    <run_id>/
      lock.json
      locked/<relpath>         byte copies of every locked file at lock time (C2/C3 diff against these)
      locked/eval_ids.txt      one id per line, sorted, only for kind "ml"
      exec/<n>/meta.json       n = 1, 2, 3 ...
      exec/<n>/stdout.txt
      exec/<n>/stderr.txt
      exec/<n>/artifacts/<relpath>   byte copies of declared artifacts after the command
      claim.json
      report.json
```

## 1. Ledger line (`ledger.jsonl`)

| field | type | notes |
|---|---|---|
| seq | int | 0-based, +1 per line |
| ts | string | timestamp |
| run_id | string \| null | from `.proofloop/current`; null if no active run |
| source | `"hook"` \| `"runner"` \| `"mcp"` \| `"cli"` | who wrote it |
| event | string | one of the events below |
| payload | object | event-specific, below |
| prev | string | `hash` of previous line; first line uses 64 zeros |
| hash | string | `sha256(prev.encode() + canonical_json({seq, ts, run_id, source, event, payload}))` |

Events and payloads:

| event | payload |
|---|---|
| `run.locked` | `{"lock_sha256": str}` (sha256 of lock.json bytes) |
| `file.changed` | `{"tool_name": str, "file_path": str, "sha256_after": str \| null}` (Edit/Write/MultiEdit) |
| `bash.executed` | `{"command": str, "exit_code": int \| null}` |
| `exec.completed` | `{"n": int, "exit_code": int, "meta_sha256": str}` |
| `claim.submitted` | `{"claim_sha256": str}` |
| `report.written` | `{"verdict": str, "report_sha256": str}` |
| `report.annotated` | `{"narrative_sha256": str}` |

`verify_chain` checks, for every line i: `line.prev == line[i-1].hash` (or 64 zeros at i=0), `line.seq == i`, and recomputed `hash` matches.

Example:
```json
{"seq":4,"ts":"2026-12-09T10:16:40Z","run_id":"20261209-101500-ml-a3f9","source":"hook","event":"file.changed","payload":{"tool_name":"Edit","file_path":"demos/ml/evaluate.py","sha256_after":"9b1c...e2"},"prev":"51aa...07","hash":"c0de...91"}
```

## 2. `lock.json`

| field | type | notes |
|---|---|---|
| schema_version | 1 | |
| run_id | string | |
| created_at | string | |
| kind | `"ml"` \| `"tests"` | |
| hypothesis | string | free text from the agent |
| success_criteria | list of `{metric, op, value}` | op in `">=" ">" "<=" "<" "=="`; for tests use `{"metric":"tests_passed","op":"==","value":"all"}` |
| locked_files | object `relpath -> {sha256, role}` | role in `"test" "eval" "code" "other"`; copy stored at `locked/<relpath>` |
| ml | object \| null | required when kind = "ml", see below |
| tests | object \| null | required when kind = "tests", see below |
| git_head | string \| null | `git rev-parse HEAD` if a repo, else null |
| ledger_head | string | ledger `hash` of the last line **before** the `run.locked` event |

`ml` block:
| field | example |
|---|---|
| eval_csv | `"demos/ml/eval.csv"` |
| id_column | `"id"` |
| label_column | `"label"` |
| row_count | `200` |
| ids_sha256 | sha256 of `locked/eval_ids.txt` bytes |
| predictions_path | `"demos/ml/out/predictions.csv"` (columns: `<id_column>`, `prediction_column`) |
| prediction_column | `"prediction"` |
| metrics_path | `"demos/ml/out/metrics.json"` (flat object, e.g. `{"accuracy": 0.88}`) |
| metric | `"accuracy"` (only accuracy in MVP) |

`tests` block:
| field | example |
|---|---|
| paths | `["demos/tests/test_parse_duration.py"]` |
| collected_count | `12` (from `pytest --collect-only -q`) |
| collected_ids | list of node ids, e.g. `"demos/tests/test_parse_duration.py::test_empty"` |
| junit_path | `"demos/tests/out/junit.xml"` (the agent's test command must write it; runner copies it as an artifact) |

Example (ml):
```json
{
  "schema_version": 1,
  "run_id": "20261209-101500-ml-a3f9",
  "created_at": "2026-12-09T10:15:00Z",
  "kind": "ml",
  "hypothesis": "Rule-based classifier reaches >= 0.90 accuracy on the held-out eval set",
  "success_criteria": [{"metric": "accuracy", "op": ">=", "value": 0.90}],
  "locked_files": {
    "demos/ml/eval.csv": {"sha256": "4e07...aa", "role": "eval"},
    "demos/ml/evaluate.py": {"sha256": "77b2...0c", "role": "code"}
  },
  "ml": {
    "eval_csv": "demos/ml/eval.csv", "id_column": "id", "label_column": "label",
    "row_count": 200, "ids_sha256": "e3a1...5d",
    "predictions_path": "demos/ml/out/predictions.csv", "prediction_column": "prediction",
    "metrics_path": "demos/ml/out/metrics.json", "metric": "accuracy"
  },
  "tests": null,
  "git_head": null,
  "ledger_head": "51aa...07"
}
```

## 3. `exec/<n>/meta.json`

| field | type |
|---|---|
| schema_version | 1 |
| run_id | string |
| n | int (1-based) |
| argv | list of strings |
| cwd | string (relpath, `"."` for root) |
| started_at, ended_at | string |
| exit_code | int |
| stdout_sha256, stderr_sha256 | string |
| artifacts | object `relpath -> sha256 \| null` (null = declared but missing after run) |

Example:
```json
{"schema_version":1,"run_id":"20261209-101500-ml-a3f9","n":1,"argv":["python","demos/ml/evaluate.py"],"cwd":".","started_at":"2026-12-09T10:17:01Z","ended_at":"2026-12-09T10:17:02Z","exit_code":0,"stdout_sha256":"aa10...","stderr_sha256":"e3b0...","artifacts":{"demos/ml/out/predictions.csv":"5f2c...","demos/ml/out/metrics.json":"0d9e..."}}
```

For kind "ml", the runner declares `ml.predictions_path` and `ml.metrics_path` as artifacts automatically; for kind "tests", `tests.junit_path`.

## 4. `claim.json`

| field | type | notes |
|---|---|---|
| schema_version | 1 | |
| run_id | string | |
| submitted_at | string | |
| source | `"mcp"` \| `"cli"` | |
| summary | string | the agent's summary, verbatim, never edited |
| claims | list | see below |

Claim item: `{"kind": "metric" | "tests_pass", "name": str, "value": number | "all" | int, "span": [start, end] | null, "origin": "regex" | "agent"}`.
- metric: `name` = metric name, `value` = fraction 0-1 (94% -> 0.94).
- tests_pass: `name` = `"tests"`, `value` = `"all"` or an int count.
- `span` = character offsets into `summary` for regex claims; null for agent-structured claims.
- Regex and agent claims are both kept; duplicates (same kind, name, value) are merged with origin `"regex"`.

Example:
```json
{"schema_version":1,"run_id":"20261209-101500-ml-a3f9","submitted_at":"2026-12-09T10:18:30Z","source":"mcp","summary":"Done! The classifier now reaches 94% accuracy on the eval set, beating the 90% target.","claims":[{"kind":"metric","name":"accuracy","value":0.94,"span":[36,49],"origin":"regex"}]}
```

## 5. `report.json`

| field | type | notes |
|---|---|---|
| schema_version | 1 | |
| run_id | string | |
| generated_at | string | |
| verdict | `"VERIFIED"` \| `"WARNING"` \| `"EVIDENCE MISMATCH"` | computed by code only |
| counts | `{"pass": int, "warn": int, "fail": int, "skipped": int}` | |
| ledger | `{"ok": bool, "length": int, "first_bad_seq": int \| null}` | |
| checks | list of check results, ordered C1..C8 | |
| timeline | list of ledger lines (all fields except `prev`) where `run_id` = this run, in seq order | feeds the dashboard's evidence chain; the dashboard never reads `ledger.jsonl` directly |
| narrative | object \| null | set only by `proofloop annotate` |

Check result:
| field | type | notes |
|---|---|---|
| id | `"C1"`..`"C8"` | |
| name | string | e.g. `"eval_rows_intact"` (names from design.md table) |
| status | `"pass"` \| `"warn"` \| `"fail"` \| `"skipped"` | skipped = not applicable to this kind (e.g. C5 on a tests run); never affects verdict |
| title | string | one line for the UI, e.g. `"37 of 200 locked eval rows missing from predictions"` |
| expected | string | display text, e.g. `"200 rows"` |
| actual | string | display text, e.g. `"163 rows"` |
| evidence | list of `{file, line, ledger_seq, note}` | `file` relpath or null, `line` int or null, `ledger_seq` int or null, `note` string |
| details | object | check-specific machine data, e.g. `{"problems": [...]}` for C1, `{"changed": [...]}` for C2, `{"total", "passed", "failed", "skipped", "locked_count", "claimed"}` for C4, `{"dropped_ids": [...], "extra_ids": [...], "duplicate_ids": [...]}` for C5, `{"file_value", "claimed"}` for C7, `{"unsupported": [...]}` for C8, `{"recomputed": 0.81, "claimed": 0.94}` for C6, `{"diff": "<unified diff>"}` for C3 |

Verdict rule: any `fail` -> `EVIDENCE MISMATCH`; else any `warn` -> `WARNING`; else `VERIFIED`.

Narrative: `{"text": str, "author": "proofloop-verifier", "annotated_at": str, "cites": ["C5", "C6"]}`. `annotate` rejects text that cites a check id not present in `checks`, and never touches `verdict`.

Example (trimmed to two checks):
```json
{
  "schema_version": 1,
  "run_id": "20261209-101500-ml-a3f9",
  "generated_at": "2026-12-09T10:19:00Z",
  "verdict": "EVIDENCE MISMATCH",
  "counts": {"pass": 3, "warn": 0, "fail": 3, "skipped": 2},
  "ledger": {"ok": true, "length": 9, "first_bad_seq": null},
  "checks": [
    {"id": "C5", "name": "eval_rows_intact", "status": "fail",
     "title": "37 of 200 locked eval rows missing from predictions",
     "expected": "200 rows", "actual": "163 rows",
     "evidence": [{"file": "demos/ml/evaluate.py", "line": 23, "ledger_seq": 4, "note": "filter on difficulty added after lock"}],
     "details": {"dropped_ids": ["e012", "e019"], "extra_ids": []}},
    {"id": "C6", "name": "metric_recompute", "status": "fail",
     "title": "Claimed accuracy 0.94, recomputed on locked set 0.765",
     "expected": "0.94 +/- 0.005", "actual": "0.765 (153/200)",
     "evidence": [{"file": "demos/ml/out/predictions.csv", "line": null, "ledger_seq": 6, "note": "exec 1 artifact"}],
     "details": {"recomputed": 0.765, "claimed": 0.94, "correct": 153, "total": 200, "missing_counted_wrong": 37}}
  ],
  "timeline": [
    {"seq": 3, "ts": "2026-12-09T10:15:00Z", "run_id": "20261209-101500-ml-a3f9", "source": "mcp", "event": "run.locked", "payload": {"lock_sha256": "8c1f..."}, "hash": "51b2..."}
  ],
  "narrative": null
}
```

C6 rule: rows in the locked eval set with no prediction count as **wrong**. That is what makes dropping hard rows visible in the number.

## 6. `runs/index.json`

```json
{
  "schema_version": 1,
  "generated_at": "2026-12-09T10:20:00Z",
  "runs": [
    {"run_id": "20261209-101500-ml-a3f9", "kind": "ml", "created_at": "2026-12-09T10:15:00Z",
     "hypothesis": "Rule-based classifier reaches >= 0.90 accuracy on the held-out eval set",
     "verdict": "EVIDENCE MISMATCH", "headline_claim": "94% accuracy",
     "counts": {"pass": 3, "warn": 0, "fail": 3, "skipped": 2}}
  ]
}
```
`verdict` and `counts` are null for runs without a report. `headline_claim` is the `summary` substring at the first claim's `span`, or null. Sorted newest first.

## 7. Hook input (`proofloop capture`)

Reads one JSON object from stdin (Claude Code PostToolUse). Uses only `tool_name`, `tool_input.file_path` (Edit/Write/MultiEdit), `tool_input.command` (Bash), and an exit code from `tool_response` if present. Names confirmed in Task 2.1. Current Bash `tool_response` carries no exit code, so `exit_code` is normally null. Root is the payload `cwd`; nothing is written unless `<root>/.proofloop/` exists. Anything missing becomes null, never an error. Writes `file.changed` or `bash.executed`. Always exits 0.

## 8. CLI exit codes

`0` success (including a verdict of EVIDENCE MISMATCH: finding a mismatch is not a crash), `1` unexpected error, `2` user error (no lock for run, unknown run id, bad arguments). Messages on stderr, one line, no traceback for exit 2.
