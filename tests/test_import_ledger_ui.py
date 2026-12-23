"""Regression tests for the three UX gaps: import report viewing,
ledger UI APIs, and a demo that really generates a sample report."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.main import app

client = TestClient(app, headers={"X-API-Token": "test-system-token"})
anon = TestClient(app)
ROOT = Path(__file__).resolve().parents[1]
SAMPLE = {
    "matches": {
        "001": {"主队": "示例主队", "客队": "示例客队",
                "胜平负": {"胜": 2.0, "平": 3.2, "负": 3.6}}
    }
}


@pytest.fixture()
def isolated_runs(tmp_path, monkeypatch):
    from dataclasses import replace

    monkeypatch.setattr(
        main_module, "settings", replace(main_module.settings, runs_path=tmp_path)
    )
    return tmp_path


def test_import_report_viewable_with_auth_and_in_history(isolated_runs):
    created = client.post(
        "/api/odds/import",
        json={"payload": SAMPLE, "source_declaration": "合成样例", "title": "导入报告"},
    )
    assert created.status_code == 200
    body = created.json()
    assert body["report_url"] == f"/imports/{body['import_id']}/report.html"

    report = client.get(body["report_url"])
    assert report.status_code == 200
    assert "去水市场隐含概率" in report.text
    assert anon.get(body["report_url"]).status_code == 401
    assert client.get("/imports/imp-000000000000/report.html").status_code == 404
    assert client.get("/imports/..%2f..%2fetc/report.html").status_code in (404, 422)

    history = client.get("/api/imports")
    assert history.status_code == 200
    imports = history.json()["imports"]
    assert [item["import_id"] for item in imports] == [body["import_id"]]
    assert imports[0]["report_url"] == body["report_url"]
    assert anon.get("/api/imports").status_code == 401


def test_ledger_predictions_list_and_settlement(isolated_runs):
    created = client.post(
        "/api/odds/import",
        json={"payload": SAMPLE, "source_declaration": "合成样例"},
    ).json()
    pid = created["ledger_prediction_ids"][0]

    listing = client.get("/api/ledger/predictions")
    assert listing.status_code == 200
    predictions = listing.json()["predictions"]
    assert len(predictions) == 1
    assert predictions[0]["prediction_id"] == pid
    assert predictions[0]["settled"] is False
    assert predictions[0]["home"] == "示例主队"
    assert anon.get("/api/ledger/predictions").status_code == 401

    settled = client.post(
        "/api/ledger/results", json={"prediction_id": pid, "outcome": "胜"}
    )
    assert settled.status_code == 200
    after = client.get("/api/ledger/predictions").json()["predictions"][0]
    assert after["settled"] is True and after["outcome"] == "胜"
    duplicate = client.post(
        "/api/ledger/results", json={"prediction_id": pid, "outcome": "平"}
    )
    assert duplicate.status_code == 422


def test_demo_generates_real_sample_report_without_ledger_pollution(isolated_runs):
    assert anon.post("/api/demo/report", json={}).status_code == 401
    demo = client.post("/api/demo/report", json={})
    assert demo.status_code == 200
    body = demo.json()
    assert body["data_origin"] == "demo_sample"
    assert body["ledger_prediction_ids"] == []
    assert len(body["health"]["valid_nums"]) == 3

    report = client.get(body["report_url"])
    assert report.status_code == 200
    assert "合成" in report.text
    assert "prob-bars" in report.text

    history = client.get("/api/imports").json()["imports"]
    assert history[0]["import_id"] == body["import_id"]
    assert history[0]["data_origin"] == "demo_sample"
    calibration = client.get("/api/ledger/calibration").json()
    assert calibration["predictions_recorded"] == 0


def test_homepage_token_top_ledger_panel_and_demo_wiring():
    html = client.get("/").text
    # Token entry is above the status strip, not buried in advanced tools.
    assert html.index('id="auth-token"') < html.index("compact-status-strip")
    assert html.index('id="auth-token"') < html.index('id="advanced-tools"')
    assert html.count('id="auth-token"') == 1
    assert 'id="ledger-panel"' in html
    assert 'id="ledger-list"' in html
    assert 'id="ledger-calibration"' in html
    assert 'href="#ledger-panel"' in html
    assert "生成样例报告" in html

    js = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
    assert "/api/demo/report" in js
    assert "/api/imports" in js
    assert "/api/ledger/predictions" in js
    assert "/api/ledger/results" in js
    assert "open-report-button" in js
    assert "打开导入报告" in js
