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

from app.ledger import record_predictions
from app.odds_health import inspect_odds_payload
from app.prediction import build_prediction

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
    ledger_path: Path | None = None,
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
    prediction = build_prediction(
        run_id=import_id,
        valid_odds_payload=payload,
        odds_health=health,
        odds_path="odds.json",
        valid_odds_path="odds.json",
        report_path="report.html",
    )
    prediction["source"].update(
        {"source_type": "user_import", "source_label": "用户自备数据导入"}
    )
    (import_dir / "prediction.json").write_text(
        json.dumps(prediction, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    ledger_entries = (
        record_predictions(ledger_path, source_id=import_id, matches=prediction["matches"])
        if ledger_path is not None
        else []
    )
    metadata["ledger_prediction_ids"] = [e["prediction_id"] for e in ledger_entries]
    (import_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (import_dir / "report.html").write_text(
        render_odds_report(
            payload,
            health,
            title=metadata["title"] or "用户导入数据报告",
            source_note=f"来源声明（仅留痕，不确权）：{metadata['source_declaration']}",
            generated_note=f"导入时间：{metadata['imported_at']}；{health['summary']}",
        ),
        encoding="utf-8",
    )
    return {**metadata, "report_file": f"imports/{import_id}/report.html", "prediction_file": f"imports/{import_id}/prediction.json", "prediction": prediction}


def _probability_summary(match: dict) -> str:
    from app.probability import match_probabilities

    market = match_probabilities(match)["markets"].get("1x2")
    if not market:
        return "—"
    parts = " / ".join(
        f"{html.escape(label)} {outcome['probability']:.1%}"
        for label, outcome in market["outcomes"].items()
    )
    return f"{parts}<br>（去水市场隐含概率，非独立模型）"


def _market_summary(match: dict) -> str:
    parts = []
    for market in ("胜平负", "让球", "让球胜平负", "总进球", "比分波胆", "比分", "半全场"):
        values = match.get(market)
        if isinstance(values, dict) and values:
            rendered = " / ".join(
                f"{html.escape(str(key))} {html.escape(str(value))}"
                for key, value in list(values.items())[:12]
            )
            parts.append(f"{html.escape(market)}：{rendered}")
    return "<br>".join(parts)


def render_odds_report(
    payload: dict,
    health: dict,
    *,
    title: str,
    source_note: str = "",
    generated_note: str = "",
    theme: str = "dark",
    intel_text: str = "",
) -> str:
    """In-repo escaped HTML renderer shared by import and report build.

    All payload-derived strings are escaped; no script is emitted, so the
    output is safe under a script-src 'none' policy for report files.
    """
    rows = []
    matches = payload.get("matches") if isinstance(payload, dict) else {}
    for num in health["valid_nums"]:
        match = matches.get(num, {}) if isinstance(matches, dict) else {}
        rows.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                html.escape(str(num)),
                html.escape(str(match.get("主队", ""))),
                html.escape(str(match.get("客队", ""))),
                _market_summary(match),
                _probability_summary(match),
            )
        )
    intel_block = (
        f"<h2>补充材料（用户提供）</h2><pre>{html.escape(intel_text[:20000])}</pre>"
        if intel_text.strip()
        else ""
    )
    return (
        "<!DOCTYPE html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">"
        f"<title>{html.escape(title)}</title>"
        "<style>body{font-family:system-ui,sans-serif;margin:2rem;line-height:1.6}"
        "table{border-collapse:collapse}td,th{border:1px solid #999;padding:.4rem .6rem;text-align:left}"
        "pre{white-space:pre-wrap}</style></head>"
        f"<body data-theme=\"{html.escape(theme)}\">"
        f"<h1>{html.escape(title)}</h1>"
        + (f"<p>{html.escape(source_note)}</p>" if source_note else "")
        + (f"<p>{html.escape(generated_note)}</p>" if generated_note else "")
        + "<table><thead><tr><th>编号</th><th>主队</th><th>客队</th><th>市场数据（用户提供）</th><th>胜平负概率</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
        f"{intel_block}"
        "<p>本报告由用户自备数据在本地生成，仅供研究学习，不构成投注建议或收益承诺。</p>"
        "</body></html>"
    )
