"""User-supplied odds data import (P0-2 option b).

No fetching, no external skill, no code execution from imported content.
Imported payloads are validated by the existing health gate, stored under
runs/imports/<id>/ with a source declaration, and rendered to a minimal
escaped HTML summary. The source declaration is a record, not a rights
grant: importing data does not make its use lawful.
"""
from __future__ import annotations

import html
import json
import secrets
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.odds_health import inspect_odds_payload

MAX_IMPORT_BYTES = 1_000_000
MAX_MATCHES = 64
MAX_DEPTH = 12
IMPORT_SCHEMA_VERSION = "1"


def _check_depth(value: Any, depth: int = 0) -> None:
    if depth > MAX_DEPTH:
        raise ValueError("import payload nesting too deep")
    if isinstance(value, dict):
        for item in value.values():
            _check_depth(item, depth + 1)
    elif isinstance(value, list):
        for item in value:
            _check_depth(item, depth + 1)


def import_odds_payload(
    payload: dict,
    *,
    source_declaration: str,
    title: str = "",
    imports_root: Path,
) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object with a matches object")
    if not source_declaration.strip():
        raise ValueError("source_declaration is required")
    encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if len(encoded) > MAX_IMPORT_BYTES:
        raise ValueError("import payload too large (max 1MB)")
    _check_depth(payload)
    matches = payload.get("matches")
    if isinstance(matches, dict) and len(matches) > MAX_MATCHES:
        raise ValueError(f"too many matches (max {MAX_MATCHES})")
    health = inspect_odds_payload(payload)
    if not health["ok"]:
        raise ValueError(health["summary"])

    import_id = "imp-" + secrets.token_hex(6)
    import_dir = Path(imports_root) / import_id
    import_dir.mkdir(parents=True, exist_ok=False)
    imported_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    (import_dir / "odds.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    metadata = {
        "import_id": import_id,
        "schema_version": IMPORT_SCHEMA_VERSION,
        "title": title,
        "source_declaration": source_declaration.strip(),
        "imported_at": imported_at,
        "health": health,
        "data_origin": "user_import",
    }
    (import_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (import_dir / "report.html").write_text(
        _render_report(payload, health, metadata), encoding="utf-8"
    )
    return {**metadata, "report_file": f"imports/{import_id}/report.html"}


def _render_report(payload: dict, health: dict, metadata: dict) -> str:
    rows = []
    for num in health["valid_nums"]:
        match = payload["matches"][num]
        rows.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                html.escape(str(num)),
                html.escape(str(match.get("主队", ""))),
                html.escape(str(match.get("客队", ""))),
            )
        )
    return (
        "<!DOCTYPE html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        f"<title>{html.escape(metadata['title'] or '用户导入数据报告')}</title></head><body>"
        "<h1>用户导入数据报告</h1>"
        f"<p>来源声明（仅留痕，不确权）：{html.escape(metadata['source_declaration'])}</p>"
        f"<p>导入时间：{html.escape(metadata['imported_at'])}；{html.escape(health['summary'])}</p>"
        "<table><thead><tr><th>编号</th><th>主队</th><th>客队</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
        "<p>本报告由用户自备数据生成，仅供研究学习，不构成投注建议。</p>"
        "</body></html>"
    )
