"""Sporttery odds fetching — disabled pending data-rights authorization.

No scraping is performed and no out-of-repo script is executed. Public
reachability of a data source is not a commercial/redistribution license
(see docs/DATA_RIGHTS.md). Users supply their own data through
POST /api/odds/import instead. Re-enabling fetching requires a recorded
authorization for the specific source and use, not a config flag flip.
"""
from __future__ import annotations

import re
from pathlib import Path

from app.skill_bridge import SkillBridge


NUM_PATTERN = re.compile(r"^\d{3}$")
SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)(api[_-]?key|token|secret|password)=\S+"),
)

FETCH_DISABLED_CODE = "external_fetch_disabled"
FETCH_DISABLED_MESSAGE = (
    "odds fetching is disabled: no data-source authorization on record "
    "(see docs/DATA_RIGHTS.md). Import user-supplied data via POST /api/odds/import."
)


class SportteryService:
    def __init__(self, bridge: SkillBridge | None = None):
        # Bridge retained for call-site compatibility; never executed.
        self.bridge = bridge or SkillBridge()

    def parse_nums(self, raw: str) -> list[str]:
        return [part for part in re.split(r"[\s,]+", raw.strip()) if part]

    def validate_nums(self, nums: list[str]) -> None:
        self._validate_nums(nums)

    def build_fetch_odds_command(self, nums: list[str], out: Path | None = None) -> list[str]:
        self._validate_nums(nums)
        raise ValueError(FETCH_DISABLED_MESSAGE)

    def fetch_odds(self, nums: list[str], out: Path | None = None, timeout: int = 30) -> dict:
        try:
            self._validate_nums(nums)
        except ValueError as exc:
            return self._failed("validation_error", str(exc))
        return self._failed(FETCH_DISABLED_CODE, FETCH_DISABLED_MESSAGE)

    @staticmethod
    def _validate_nums(nums: list[str]) -> None:
        if not nums:
            raise ValueError("nums must include at least one 3-digit match number")
        invalid = [num for num in nums if not NUM_PATTERN.fullmatch(num)]
        if invalid:
            raise ValueError("nums must be 3-digit numeric strings")

    @staticmethod
    def _failed(code: str, message: str) -> dict:
        return {"ok": False, "error": {"code": code, "message": message}}


def scrub_output(value: str | None) -> str:
    text = value or ""
    for pattern in SECRET_PATTERNS:
        text = pattern.sub(lambda match: f"{match.group(1)}=[redacted]", text)
    return text
