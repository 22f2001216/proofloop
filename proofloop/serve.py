"""Dashboard serving and single-file export (Task 3.3)."""

from __future__ import annotations

import base64
import json
import re
import shutil
import tempfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from proofloop._io import utc_now, write_json

# shortcut: assumes a source checkout with dashboard/ beside the package; ship dist as package data if published.
DIST = Path(__file__).resolve().parent.parent / "dashboard" / "dist"
RUN_FILES = ("lock.json", "claim.json", "report.json")
FONT_MIME = {".woff2": "font/woff2", ".woff": "font/woff"}


def _runs(root: Path) -> list[Path]:
    base = Path(root) / ".proofloop" / "runs"
    return sorted(d for d in base.glob("*") if (d / "lock.json").exists()) if base.is_dir() else []


def _load(p: Path):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _entry(d: Path) -> dict:
    lock, claim, report = (_load(d / f) for f in RUN_FILES)
    headline = None
    if claim and claim.get("claims") and claim["claims"][0].get("span"):
        a, b = claim["claims"][0]["span"]
        headline = claim["summary"][a:b]
    return {
        "run_id": lock["run_id"],
        "kind": lock["kind"],
        "created_at": lock["created_at"],
        "hypothesis": lock["hypothesis"],
        "verdict": report["verdict"] if report else None,
        "headline_claim": headline,
        "counts": report["counts"] if report else None,
    }


def build_index(root: Path) -> dict:
    """runs/index.json per schema section 6, newest first."""
    runs = sorted((_entry(d) for d in _runs(root)),
                  key=lambda r: (r["created_at"], r["run_id"]), reverse=True)
    return {"schema_version": 1, "generated_at": utc_now(), "runs": runs}


def _require_dist(dist: Path) -> Path:
    if not (dist / "index.html").exists():
        raise ValueError(f"dashboard not built at {dist}: cd dashboard && npm run build")
    return dist


def stage(root: Path, dist: Path, dest: Path) -> Path:
    """Copy the built dashboard minus its dev fixtures, then this project's runs."""
    dist = _require_dist(Path(dist))
    shutil.copytree(dist, dest, ignore=lambda d, _n: ["runs"] if Path(d) == dist else [])
    for d in _runs(root):
        for f in RUN_FILES:
            if (d / f).exists():
                (dest / "runs" / d.name).mkdir(parents=True, exist_ok=True)
                shutil.copy2(d / f, dest / "runs" / d.name / f)
    write_json(dest / "runs" / "index.json", build_index(root))
    return dest


def serve(root: Path, port: int = 8787, dist: Path | None = None) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="proofloop-serve-"))
    try:
        site = stage(root, dist or DIST, tmp / "site")
        handler = partial(SimpleHTTPRequestHandler, directory=str(site))
        with ThreadingHTTPServer(("127.0.0.1", port), handler) as httpd:
            print(f"ProofLoop dashboard: http://127.0.0.1:{port}/  (Ctrl+C to stop)", flush=True)
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                pass
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def export_html(root: Path, run_id: str, dist: Path | None = None) -> str:
    """One offline HTML file: built JS and CSS inlined, fonts as data URLs, run JSON embedded."""
    dist = _require_dist(Path(dist or DIST))
    d = Path(root) / ".proofloop" / "runs" / run_id
    if not (d / "lock.json").exists():
        raise ValueError(f"unknown run: {run_id}")
    if not (d / "report.json").exists():
        raise ValueError(f"no report for {run_id}: run proofloop verify first")
    data = {"run_id": run_id, **{f[:-5]: _load(d / f) for f in RUN_FILES}}
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")

    def asset(name: str) -> Path:
        return dist / "assets" / name

    def font(m: re.Match) -> str:
        p = asset(m.group(1))
        mime = FONT_MIME.get(p.suffix, "application/octet-stream")
        return f"url(data:{mime};base64,{base64.b64encode(p.read_bytes()).decode()})"

    def script(m: re.Match) -> str:
        js = asset(m.group(1)).read_text(encoding="utf-8").replace("</script", "<\\/script")
        return f'<script type="module">{js}</script>'

    def style(m: re.Match) -> str:
        css = asset(m.group(1)).read_text(encoding="utf-8")
        css = re.sub(r"url\(['\"]?/assets/([^)'\"]+)['\"]?\)", font, css)
        css = css.replace("</style", "<\\/style")
        return f"<style>{css}</style>"

    html = (dist / "index.html").read_text(encoding="utf-8")
    html = re.sub(r'<script type="module" crossorigin src="/assets/([^"]+)"></script>', script, html)
    html = re.sub(r'<link rel="stylesheet" crossorigin href="/assets/([^"]+)">', style, html)
    data_tag = f'<script type="application/json" id="proofloop-export">{payload}</script>'
    return html.replace("</head>", f"{data_tag}\n</head>", 1)
