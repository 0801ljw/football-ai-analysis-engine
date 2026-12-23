"""In-repo report renderer (replaces the out-of-repo Hermes skill script).

Reads a user-supplied odds JSON file, runs the existing health gate, and
writes an escaped HTML report. No subprocess, no fetching, no external
skill. Odds data provenance/rights remain the supplier's responsibility
(see docs/DATA_RIGHTS.md).
"""
from __future__ import annotations

from pathlib import Path

from app.import_service import render_odds_report
from app.odds_health import inspect_odds_payload, load_odds_file
from app.skill_bridge import SkillBridge


ALLOWED_THEMES: frozenset[str] = frozenset({"dark", "purple", "blue"})
RENDERER_ID = "in-repo-report-renderer"


class ReportService:
    def __init__(self, bridge: SkillBridge | None = None):
        # Bridge retained for call-site compatibility; never executed.
        self.bridge = bridge or SkillBridge()

    def build_report_command(
        self,
        odds_path: Path,
        out_path: Path,
        title: str,
        theme: str = "dark",
        intel_path: Path | None = None,
    ) -> list[str]:
        """Dry-run descriptor of the in-repo render plan (not a shell command)."""
        if theme not in ALLOWED_THEMES:
            raise ValueError("theme must be one of: blue, dark, purple")
        command = [
            RENDERER_ID,
            "--odds",
            str(odds_path),
            "--out",
            str(out_path),
            "--title",
            title,
            "--theme",
            theme,
        ]
        if intel_path is not None:
            command.extend(["--intel", str(intel_path)])
        return command

    def generate_report_file(
        self,
        odds_path: Path,
        out_path: Path,
        title: str,
        theme: str = "dark",
        intel_path: Path | None = None,
        timeout: int = 30,
    ) -> dict:
        if theme not in ALLOWED_THEMES:
            return self._failed("validation_error", "theme must be one of: blue, dark, purple")
        odds_path = Path(odds_path)
        out_path = Path(out_path)
        if not odds_path.exists() or not odds_path.is_file():
            return self._failed("odds_missing", f"odds file not found: {odds_path}")
        payload = load_odds_file(odds_path)
        if "_load_error" in payload:
            return self._failed("odds_invalid", str(payload["_load_error"]))
        health = inspect_odds_payload(payload)
        if not health["ok"]:
            return self._failed("no_valid_matches", health["summary"])
        intel_text = ""
        if intel_path is not None and Path(intel_path).exists():
            intel_text = Path(intel_path).read_text(encoding="utf-8", errors="replace")
        html_text = render_odds_report(
            payload,
            health,
            title=title or "数据研究报告",
            source_note="数据来源：用户自备文件（来源与权利由提供方负责，见 docs/DATA_RIGHTS.md）",
            generated_note=health["summary"],
            theme=theme,
            intel_text=intel_text,
        )
        try:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(html_text, encoding="utf-8")
        except OSError as exc:
            return self._failed("execution_error", str(exc))
        return {
            "ok": True,
            "renderer": RENDERER_ID,
            "out_path": str(out_path),
            "valid_nums": health["valid_nums"],
            "health": health,
        }

    @staticmethod
    def _failed(code: str, message: str) -> dict:
        return {"ok": False, "error": {"code": code, "message": message}}
