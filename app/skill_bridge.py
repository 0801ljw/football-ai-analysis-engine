"""External skill bridge — disabled.

The out-of-repo Hermes skill (fetch_sporttery.py / gen_multi_market_report.py)
is no longer invoked, probed, or required. Its code and data rights were
never verified for redistribution, so the call path is cut rather than
vendored. Supported data entry is user-supplied import
(POST /api/odds/import); report rendering is in-repo
(app.report_service). This stub keeps the old status shape so existing
clients get an explicit disabled answer instead of a silent fallback.
"""
from __future__ import annotations

from pathlib import Path


EXPECTED_SCRIPTS: tuple[str, ...] = (
    "fetch_sporttery.py",
    "gen_multi_market_report.py",
    "fuse_correct_score.py",
    "update_live_odds.py",
)

EXTERNAL_SKILL_DISABLED_REASON = (
    "external Hermes skill call path is disabled: code/data rights unverified; "
    "use user-supplied import (POST /api/odds/import) and the in-repo report renderer"
)


class SkillBridge:
    """Disabled stub; never executes or probes out-of-repo skill scripts."""

    def __init__(self, skill_path: str | Path | None = None):
        # Retained only for call-site compatibility; never read or executed.
        self.skill_path = Path(skill_path) if skill_path else Path("")
        self.scripts_path = self.skill_path / "scripts"
        self.data_path = self.skill_path / "data"

    def available(self) -> bool:
        return False

    def script_path(self, name: str) -> Path:
        return self.scripts_path / name

    def has_script(self, name: str) -> bool:
        return False

    def describe(self) -> dict:
        return {
            "skill_path": str(self.skill_path),
            "available": False,
            "disabled": True,
            "reason": EXTERNAL_SKILL_DISABLED_REASON,
            "replacement": "POST /api/odds/import (user-supplied data) + in-repo report renderer",
            "scripts": {name: False for name in EXPECTED_SCRIPTS},
        }
