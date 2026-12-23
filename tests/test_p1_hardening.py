"""P1 hardening: CSP, import UI, secret scan, CI lock, data-rights record."""
import json
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.run_manager import RunManager, classify_run_failure

ROOT = Path(__file__).resolve().parent.parent
client = TestClient(app, headers={"X-API-Token": "test-system-token"})


def test_security_headers_and_csp_on_pages_and_api():
    for path in ("/", "/api/matches"):
        response = client.get(path)
        assert response.status_code == 200
        csp = response.headers["content-security-policy"]
        assert "default-src 'self'" in csp
        assert "script-src 'self'" in csp
        assert "object-src 'none'" in csp
        assert "frame-ancestors 'none'" in csp
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"


def test_import_ui_panel_and_wiring_present():
    html = client.get("/").text
    assert 'id="odds-import-panel"' in html
    assert 'id="odds-import-form"' in html
    assert 'name="source_declaration"' in html
    assert 'name="payload_file"' in html
    assert 'name="payload_text"' in html
    assert "来源声明仅留痕、不确权" in html
    app_js = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
    assert 'postJson("/api/odds/import"' in app_js
    assert "odds-import-sample-button" in app_js
    # Consumer/advanced discover no longer calls the disabled fetch endpoint.
    assert 'postJson("/api/odds/discover"' not in app_js


def test_tauri_csp_is_set_not_null():
    config = json.loads((ROOT / "desktop/src-tauri/tauri.conf.json").read_text(encoding="utf-8"))
    csp = config["app"]["security"]["csp"]
    assert isinstance(csp, str) and "default-src 'self'" in csp
    assert "object-src 'none'" in csp


def test_ci_workflow_locks_tests_version_and_secret_scan():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "python -m pytest -q" in workflow
    assert "scripts/check_version_consistency.py" in workflow
    assert "scripts/scan_secrets.py" in workflow
    assert "contents: read" in workflow


def test_secret_scan_clean_on_repo_and_detects_planted(tmp_path):
    clean = subprocess.run(
        [sys.executable, str(ROOT / "scripts/scan_secrets.py"), str(ROOT)],
        capture_output=True, text=True, timeout=60,
    )
    assert clean.returncode == 0, clean.stdout + clean.stderr

    planted = tmp_path / "leak.py"
    planted_value = "live-credential-" + "value-123456"
    planted.write_text("api_" + "key = " + repr(planted_value) + "\n", encoding="utf-8")
    dirty = subprocess.run(
        [sys.executable, str(ROOT / "scripts/scan_secrets.py"), str(tmp_path)],
        capture_output=True, text=True, timeout=60,
    )
    assert dirty.returncode == 1
    assert "leak.py:1" in dirty.stdout
    assert planted_value not in dirty.stdout


def test_data_rights_record_covers_each_source():
    doc = (ROOT / "docs/DATA_RIGHTS.md").read_text(encoding="utf-8")
    for source in ("Sporttery", "Hermes skill", "The Odds API", "用户自备导入", "demo"):
        assert source in doc
    assert "未取得授权 = 不启用抓取" in doc
    assert "HOLD" in doc


def test_real_run_fails_closed_with_fetch_disabled(tmp_path):
    manager = RunManager(root=tmp_path / "runs")
    result = manager.create_run(["086"], "真实流程", dry_run=False)
    assert result["status"] == "failed"
    step = result["log"]["steps"]["fetch_odds"]
    assert step["error"]["code"] == "external_fetch_disabled"
    assert classify_run_failure(result["log"]) == "external_fetch_disabled"


def test_v3_dark_theme_and_probability_bars():
    css = Path("app/static/style.css").read_text(encoding="utf-8")
    assert "v3 dark unified theme" in css
    assert ".prob-fill" in css and "@media (max-width: 720px)" in css
    assert "http://" not in css and "https://" not in css
    html_text = Path("app/templates/index.html").read_text(encoding="utf-8")
    assert 'href="#odds-import-panel">导入数据</a>' in html_text
    from app.import_service import render_odds_report
    report = render_odds_report(
        {"matches": {"001": {"主队": "A", "客队": "B", "胜平负": {"胜": 2.0, "平": 3.2, "负": 3.6}}}},
        {"valid_nums": ["001"]}, title="t",
    )
    assert 'class="prob-bars"' in report and "prob-fill" in report
    assert "去水市场隐含概率" in report
