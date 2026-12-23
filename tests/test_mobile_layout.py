"""Mobile browser layout guards (iPhone 390px audit, 2026-12-23)."""
from pathlib import Path

CSS = Path("app/static/style.css").read_text(encoding="utf-8")
INDEX = Path("app/templates/index.html").read_text(encoding="utf-8")
IMPORT_SERVICE = Path("app/import_service.py").read_text(encoding="utf-8")


def test_viewport_fit_cover():
    assert "viewport-fit=cover" in INDEX
    assert "viewport-fit=cover" in IMPORT_SERVICE


def test_tap_targets_at_least_44px():
    assert ".secondary-button { min-height: 44px; }" in CSS
    assert ".pitchmind-links a, .advanced-nav-link" in CSS
    assert "min-height: 44px; white-space: nowrap" in CSS
    assert ".advanced-tools > summary" in CSS


def test_no_horizontal_scroll_guards():
    assert "overflow-x: clip" in CSS
    assert "overflow-wrap: anywhere" in CSS


def test_mobile_nav_single_row_and_ios_zoom_guard():
    assert "grid-template-columns: repeat(4, 1fr)" in CSS
    assert "input, select, textarea { font-size: 16px; }" in CSS
    assert "env(safe-area-inset-bottom)" in CSS


def test_import_report_table_scrolls_on_mobile():
    assert "table-wrap" in IMPORT_SERVICE
    assert "min-width:560px" in IMPORT_SERVICE
