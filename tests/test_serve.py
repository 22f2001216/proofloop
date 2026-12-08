"""Task 3.3: runs index, serve staging, single-file export."""

import json
import re
import shutil
from pathlib import Path

import pytest

from proofloop.cli import main
from proofloop.serve import build_index, export_html, stage

FIXTURES = Path(__file__).resolve().parent.parent / "dashboard" / "public" / "runs"
SABOTAGE = "20261207-213034-ml-b06b"


@pytest.fixture
def project(tmp_path):
    runs = tmp_path / ".proofloop" / "runs"
    for d in FIXTURES.iterdir():
        if d.is_dir():
            shutil.copytree(d, runs / d.name)
    return tmp_path


@pytest.fixture
def dist(tmp_path):
    d = tmp_path / "dist"
    (d / "assets").mkdir(parents=True)
    (d / "runs").mkdir()
    (d / "runs" / "index.json").write_text('{"stale": true}', encoding="utf-8")
    (d / "index.html").write_text(
        '<!doctype html><html><head>'
        '<script type="module" crossorigin src="/assets/app.js"></script>'
        '<link rel="stylesheet" crossorigin href="/assets/app.css">'
        '</head><body><div id="root"></div></body></html>', encoding="utf-8")
    (d / "assets" / "app.js").write_text('console.log("</script>")', encoding="utf-8")
    (d / "assets" / "app.css").write_text(
        '@font-face{src:url(/assets/f.woff2) format("woff2")}body{color:red}', encoding="utf-8")
    (d / "assets" / "f.woff2").write_bytes(b"\x00font")
    return d


def test_build_index_matches_schema_fixture(project):
    expected = json.loads((FIXTURES / "index.json").read_text(encoding="utf-8"))
    got = build_index(project)
    assert got["schema_version"] == 1 and got["generated_at"]
    assert got["runs"] == expected["runs"]


def test_build_index_run_without_report_has_null_verdict(project):
    (project / ".proofloop" / "runs" / SABOTAGE / "report.json").unlink()
    run = next(r for r in build_index(project)["runs"] if r["run_id"] == SABOTAGE)
    assert run["verdict"] is None and run["counts"] is None


def test_build_index_empty_project(tmp_path):
    assert build_index(tmp_path)["runs"] == []


def test_stage_replaces_fixture_runs_with_real_runs(project, dist, tmp_path):
    out = stage(project, dist, tmp_path / "site")
    assert (out / "index.html").exists() and (out / "assets" / "app.js").exists()
    index = json.loads((out / "runs" / "index.json").read_text(encoding="utf-8"))
    assert len(index["runs"]) == 3
    assert (out / "runs" / SABOTAGE / "report.json").exists()
    assert not (out / "runs" / SABOTAGE / "ledger.jsonl").exists()


def test_export_is_self_contained_and_carries_the_report(project, dist):
    html = export_html(project, SABOTAGE, dist)
    assert "/assets/" not in html
    assert "data:font/woff2;base64," in html and "color:red" in html
    assert "<\\/script>" in html  # inlined JS cannot close its own tag
    m = re.search(r'<script type="application/json" id="proofloop-export">(.*?)</script>', html, re.S)
    data = json.loads(m.group(1))
    assert data["run_id"] == SABOTAGE
    assert data["report"]["verdict"] == "EVIDENCE MISMATCH"
    assert data["claim"]["summary"] and data["lock"]["run_id"] == SABOTAGE


def test_export_escapes_html_in_run_data(project, dist):
    claim = project / ".proofloop" / "runs" / SABOTAGE / "claim.json"
    c = json.loads(claim.read_text(encoding="utf-8"))
    c["summary"] = "done </script><script>alert(1)</script>"
    claim.write_text(json.dumps(c), encoding="utf-8")
    html = export_html(project, SABOTAGE, dist)
    assert "alert(1)</script>" not in html


def test_export_without_report_raises(project, dist):
    (project / ".proofloop" / "runs" / SABOTAGE / "report.json").unlink()
    with pytest.raises(ValueError, match="proofloop verify"):
        export_html(project, SABOTAGE, dist)


def test_cli_export_writes_file(project, dist, monkeypatch, capsys):
    monkeypatch.chdir(project)
    monkeypatch.setattr("proofloop.serve.DIST", dist)
    assert main(["export", SABOTAGE]) == 0
    out = project / f"proofloop-{SABOTAGE}.html"
    assert "EVIDENCE MISMATCH" in out.read_text(encoding="utf-8")


def test_cli_export_missing_dist_exit_2(project, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(project)
    monkeypatch.setattr("proofloop.serve.DIST", tmp_path / "nope")
    assert main(["export", SABOTAGE]) == 2
    assert "npm run build" in capsys.readouterr().err
