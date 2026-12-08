"""Command-line interface for ProofLoop."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

SUBCOMMANDS: tuple[tuple[str, str], ...] = (
    ("lock", "Lock evaluation files, hypothesis, and success criteria for a run"),
    ("capture", "Capture tool-use hook event from stdin into the ledger"),
    ("run", "Execute a command and record stdout, stderr, exit code, and artifacts"),
    ("claim", "Submit an agent summary and extracted claims for a run"),
    ("verify", "Run deterministic checks C1-C8 and write report.json"),
    ("annotate", "Attach an isolated verifier narrative to report.json"),
    ("serve", "Serve the local dashboard and run reports"),
    ("export", "Export a single self-contained HTML report for a run"),
    ("demo", "Replay built-in demo scenarios"),
)


def _run_id(given: str | None) -> str:
    from proofloop import ledger

    run_id = given or ledger.current_run(Path.cwd())
    if not run_id:
        raise ValueError("no run id given and no current run")
    return run_id


def _lock_handler(args: argparse.Namespace) -> int:
    import json

    from proofloop.lock import create_lock

    try:
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
        missing = [k for k in ("kind", "hypothesis", "criteria", "files") if not isinstance(spec, dict) or k not in spec]
        if missing:
            raise ValueError(f"lock spec needs a JSON object with: {', '.join(missing)}")
        lock = create_lock(Path.cwd(), spec.get("kind"), spec.get("hypothesis"), spec.get("criteria"),
                           spec.get("files"), ml=spec.get("ml"), tests=spec.get("tests"))
    except (OSError, ValueError) as e:  # JSONDecodeError is a ValueError
        print(f"proofloop: {e}", file=sys.stderr)
        return 2
    print(lock["run_id"])
    return 0


def _run_handler(args: argparse.Namespace) -> int:
    from proofloop.runner import run_cmd

    argv = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
    try:
        if not argv:
            raise ValueError("no command given: proofloop run [--run-id ID] -- <command>")
        meta = run_cmd(Path.cwd(), _run_id(args.run_id), argv, [])
    except ValueError as e:
        print(f"proofloop: {e}", file=sys.stderr)
        return 2
    print(f"exec {meta['n']}: exit {meta['exit_code']}")
    return 0


def _claim_handler(args: argparse.Namespace) -> int:
    from proofloop.claims import submit_claim

    try:
        claim = submit_claim(Path.cwd(), _run_id(args.run_id), args.summary)
    except ValueError as e:
        print(f"proofloop: {e}", file=sys.stderr)
        return 2
    for c in claim["claims"]:
        print(f"{c['kind']} {c['name']} = {c['value']}")
    return 0


def _verify_handler(args: argparse.Namespace) -> int:
    from proofloop.verify import verify

    try:
        report = verify(Path.cwd(), args.run_id)
    except ValueError as e:
        print(f"proofloop: {e}", file=sys.stderr)
        return 2
    print(f"{report['run_id']}: {report['verdict']}")
    for c in report["checks"]:
        print(f"  {c['id']} {c['status']:<7} {c['title']}")
    return 0


def _demo_handler(args: argparse.Namespace) -> int:
    from proofloop.demo import run_demo

    try:
        root, results = run_demo(args.names or ["all"], out=args.out)
    except ValueError as e:
        print(f"proofloop: {e}", file=sys.stderr)
        return 2
    print(root)
    for r in results:
        print(f"{r['scenario']}: {r['verdict']} (expected {r['expected']}) {r['run_id']}")
    return 0 if all(r["ok"] for r in results) else 1


def _capture_handler(_args: argparse.Namespace) -> int:
    from proofloop.capture import capture

    try:
        text = sys.stdin.read()
    except Exception:
        return 0
    return capture(text, Path.cwd())


def _annotate_handler(args: argparse.Namespace) -> int:
    from proofloop.annotate import annotate

    try:
        n = annotate(Path.cwd(), args.run_id, sys.stdin.read())
    except ValueError as e:
        print(f"proofloop: {e}", file=sys.stderr)
        return 2
    print(f"narrative attached, cites {' '.join(n['cites'])}")
    return 0


def _serve_handler(args: argparse.Namespace) -> int:
    from proofloop import serve

    try:
        serve.serve(Path.cwd(), args.port)
    except (ValueError, OSError) as e:
        print(f"proofloop: {e}", file=sys.stderr)
        return 2
    return 0


def _export_handler(args: argparse.Namespace) -> int:
    from proofloop import serve

    try:
        run_id = _run_id(args.run_id)
        out = args.out or Path.cwd() / f"proofloop-{run_id}.html"
        out.write_text(serve.export_html(Path.cwd(), run_id), encoding="utf-8")
    except ValueError as e:
        print(f"proofloop: {e}", file=sys.stderr)
        return 2
    print(out)
    return 0


HANDLERS = {"lock": _lock_handler, "run": _run_handler, "claim": _claim_handler, "verify": _verify_handler, "demo": _demo_handler, "capture": _capture_handler,
            "annotate": _annotate_handler, "serve": _serve_handler, "export": _export_handler}


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level ProofLoop argument parser."""
    parser = argparse.ArgumentParser(
        prog="proofloop",
        description="Tamper-evident verification loop for AI agent claims.",
    )
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")
    for name, help_text in SUBCOMMANDS:
        sub = subparsers.add_parser(name, help=help_text, description=help_text)
        sub.set_defaults(func=HANDLERS[name])
        if name in ("verify", "annotate", "export", "claim"):
            sub.add_argument("run_id", nargs="?", help="run id (default: .proofloop/current)")
        if name == "lock":
            sub.add_argument("spec", type=Path, help="JSON file with kind, hypothesis, criteria, files, ml/tests (same fields as proofloop_lock)")
        elif name == "run":
            sub.add_argument("--run-id", default=None, help="run id (default: .proofloop/current)")
            sub.add_argument("argv", nargs=argparse.REMAINDER, help="-- command and arguments")
        elif name == "claim":
            sub.add_argument("--summary", required=True, help="the exact final summary, verbatim")
        elif name == "export":
            sub.add_argument("--out", type=Path, default=None, help="output HTML path")
        elif name == "serve":
            sub.add_argument("--port", type=int, default=8787, help="port on 127.0.0.1 (default 8787)")
        if name == "demo":
            sub.add_argument("names", nargs="*", default=["all"], help="scenario names or 'all'")
            sub.add_argument("--out", type=Path, default=None, help="output project directory")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the proofloop CLI."""
    parser = build_parser()
    args, _unknown = parser.parse_known_args(argv)
    handler = getattr(args, "func", None)
    if handler is None:
        parser.print_help()
        return 2
    return int(handler(args))


if __name__ == "__main__":
    raise SystemExit(main())
