from pathlib import Path

from app.skill_bridge import SkillBridge


def test_skill_bridge_is_disabled_even_if_scripts_exist(tmp_path: Path):
    skill_path = tmp_path / "skill"
    scripts_path = skill_path / "scripts"
    scripts_path.mkdir(parents=True)
    (scripts_path / "fetch_sporttery.py").write_text("# test\n", encoding="utf-8")
    (scripts_path / "gen_multi_market_report.py").write_text("# test\n", encoding="utf-8")

    bridge = SkillBridge(skill_path)

    assert bridge.available() is False
    assert bridge.has_script("fetch_sporttery.py") is False
    description = bridge.describe()
    assert description["available"] is False
    assert description["disabled"] is True
    assert "disabled" in description["reason"]
    assert "/api/odds/import" in description["replacement"]
    assert all(value is False for value in description["scripts"].values())


def test_skill_bridge_missing_path_is_unavailable(tmp_path: Path):
    bridge = SkillBridge(tmp_path / "missing")

    assert bridge.available() is False
    assert bridge.has_script("fetch_sporttery.py") is False
    assert bridge.describe()["available"] is False
