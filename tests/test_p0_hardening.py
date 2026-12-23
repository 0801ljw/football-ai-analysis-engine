"""P0 hardening regression tests (PLA-391 wave)."""
from pathlib import Path

from fastapi.testclient import TestClient

from app.auth import AuthManager
from app.config import Settings
from app.main import app
from app.version import __version__

ROOT = Path(__file__).resolve().parents[1]
anon = TestClient(app)
authed = TestClient(app, headers={"X-API-Token": "test-system-token"})


def test_no_anonymous_admin_and_write_routes_require_token(monkeypatch, tmp_path):
    auth = AuthManager(tmp_path / "auth.db")
    monkeypatch.setattr("app.main.get_auth_manager", lambda: auth)
    monkeypatch.setattr("app.main.settings", Settings(api_token="", desktop_mode=False))
    for method, path, body in [
        ("POST", "/api/generate", {"match_id": "demo-001"}),
        ("POST", "/api/odds/fetch", {"nums": "086"}),
        ("POST", "/api/odds/discover", {"nums": "086"}),
        ("POST", "/api/reports/build", {"odds_path": "x", "out_path": "y", "title": "t"}),
        ("POST", "/api/runs/recover", None),
        ("POST", "/api/admin/users", {"username": "x", "role": "admin"}),
        ("GET", "/api/me", None),
        ("GET", "/api/runs/queue", None),
    ]:
        resp = anon.request(method, path, json=body)
        assert resp.status_code == 401, (method, path, resp.status_code)


def test_desktop_loopback_local_user_is_not_admin(monkeypatch, tmp_path):
    auth = AuthManager(tmp_path / "auth.db")
    monkeypatch.setattr("app.main.get_auth_manager", lambda: auth)
    monkeypatch.setattr(
        "app.main.settings", Settings(api_token="", desktop_mode=True, host="127.0.0.1")
    )
    me = anon.get("/api/me")
    assert me.status_code == 200
    assert me.json()["user"]["role"] == "user"
    assert anon.get("/api/admin/users").status_code == 403


def test_user_import_round_trip_and_escaping(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "app.main.settings",
        Settings(api_token="test-system-token", runs_path=tmp_path / "runs"),
    )
    payload = {
        "matches": {
            "001": {"主队": "<script>alert(1)</script>", "客队": "示例客队", "胜平负": {}}
        }
    }
    resp = authed.post(
        "/api/odds/import",
        json={"payload": payload, "source_declaration": "自备数据", "title": "导入测试"},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["health"]["valid_nums"] == ["001"]
    report = (tmp_path / "runs" / data["report_file"]).read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in report
    assert "&lt;script&gt;" in report

    bad = authed.post(
        "/api/odds/import",
        json={"payload": {"matches": {}}, "source_declaration": "自备数据"},
    )
    assert bad.status_code == 422
    assert anon.post(
        "/api/odds/import",
        json={"payload": payload, "source_declaration": "x"},
    ).status_code in (401, 403)


def test_version_single_source_consistency():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "check_version", ROOT / "scripts/check_version_consistency.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.check() == []
    assert __version__ == "0.1.0"


def test_license_and_no_accuracy_claims():
    assert "All rights reserved" in (ROOT / "LICENSE").read_text()
    for rel in ["README.md", "docs/i18n/README.zh-CN.md"]:
        text = (ROOT / rel).read_text()
        assert "74.4" not in text and "38.4" not in text
        assert "pitchmind-performance" not in text
