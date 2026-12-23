import json
from pathlib import Path

import pytest

from app.report_service import ReportService
from app.skill_bridge import SkillBridge
from app.sporttery_service import SportteryService


def test_parse_nums_accepts_spaces_and_commas(tmp_path: Path):
    service = SportteryService(SkillBridge(tmp_path / "missing"))

    assert service.parse_nums("086 087,088") == ["086", "087", "088"]


def test_fetch_odds_is_disabled_without_authorization(tmp_path: Path):
    service = SportteryService(SkillBridge(tmp_path / "missing"))

    result = service.fetch_odds(["086"])

    assert result["ok"] is False
    assert result["error"]["code"] == "external_fetch_disabled"
    assert "/api/odds/import" in result["error"]["message"]
    with pytest.raises(ValueError, match="disabled"):
        service.build_fetch_odds_command(["086"], out=tmp_path / "odds.json")


def test_fetch_odds_still_validates_nums(tmp_path: Path):
    service = SportteryService(SkillBridge(tmp_path / "missing"))

    result = service.fetch_odds(["86"])

    assert result["ok"] is False
    assert result["error"]["code"] == "validation_error"
    with pytest.raises(ValueError):
        service.validate_nums(["08a"])


def test_build_report_command_is_in_repo_descriptor(tmp_path: Path):
    service = ReportService(SkillBridge(tmp_path / "missing"))

    command = service.build_report_command(
        odds_path=tmp_path / "odds.json",
        out_path=tmp_path / "report.html",
        title="世界杯数据推演",
        theme="blue",
        intel_path=tmp_path / "intel.md",
    )

    assert command[0] == "in-repo-report-renderer"
    assert "--theme" in command
    assert "gen_multi_market_report.py" not in " ".join(command)
    with pytest.raises(ValueError):
        service.build_report_command(tmp_path / "odds.json", tmp_path / "report.html", "x", "light")


def test_generate_report_file_renders_in_repo_and_escapes(tmp_path: Path):
    odds_path = tmp_path / "odds.json"
    odds_path.write_text(
        json.dumps(
            {
                "matches": {
                    "086": {
                        "主队": "<script>alert(1)</script>",
                        "客队": "德国",
                        "胜平负": {"胜": 2.0, "平": 3.2, "负": 3.6},
                    }
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    out_path = tmp_path / "nested" / "report.html"
    service = ReportService(SkillBridge(tmp_path / "missing"))

    result = service.generate_report_file(odds_path, out_path, "测试报告")

    assert result["ok"] is True
    assert result["renderer"] == "in-repo-report-renderer"
    html_text = out_path.read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in html_text
    assert "&lt;script&gt;" in html_text
    assert "德国" in html_text
    assert "不构成投注建议" in html_text


def test_generate_report_file_missing_odds_is_structured_error(tmp_path: Path):
    service = ReportService(SkillBridge(tmp_path / "missing"))

    result = service.generate_report_file(tmp_path / "odds.json", tmp_path / "report.html", "title")

    assert result["ok"] is False
    assert result["error"]["code"] == "odds_missing"
