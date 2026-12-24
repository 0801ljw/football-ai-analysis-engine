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
    data_origin: str = "user_import",
    model_bundle=None,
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
        "data_origin": data_origin,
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
    if model_bundle is not None:
        for match in prediction["matches"]:
            market = (match.get("probabilities") or {}).get("markets", {}).get("1x2")
            market_probabilities = (
                {
                    label: outcome["probability"]
                    for label, outcome in market["outcomes"].items()
                }
                if market
                else None
            )
            match["model"] = model_bundle.predict_match(
                match.get("home", ""), match.get("away", ""), market_probabilities
            )
        prediction["model_status"] = model_bundle.status()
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
            model_by_num={
                m["num"]: m["model"] for m in prediction["matches"] if m.get("model")
            },
            title=metadata["title"] or "用户导入数据报告",
            source_note=f"来源声明（仅留痕，不确权）：{metadata['source_declaration']}",
            generated_note=f"导入时间：{metadata['imported_at']}；{health['summary']}",
        ),
        encoding="utf-8",
    )
    return {
        **metadata,
        "report_file": f"imports/{import_id}/report.html",
        "report_url": f"/imports/{import_id}/report.html",
        "prediction_file": f"imports/{import_id}/prediction.json",
        "prediction": prediction,
    }


def list_imports(imports_root: Path) -> list[dict]:
    """Import history for the workbench, newest first; metadata only."""
    root = Path(imports_root)
    if not root.exists():
        return []
    items = []
    for metadata_path in root.glob("imp-*/metadata.json"):
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        import_id = str(metadata.get("import_id") or metadata_path.parent.name)
        if not (metadata_path.parent / "report.html").exists():
            continue
        items.append(
            {
                "import_id": import_id,
                "title": metadata.get("title") or "用户导入数据报告",
                "source_declaration": metadata.get("source_declaration", ""),
                "imported_at": metadata.get("imported_at", ""),
                "data_origin": metadata.get("data_origin", "user_import"),
                "health": metadata.get("health", {}),
                "ledger_prediction_ids": metadata.get("ledger_prediction_ids", []),
                "report_url": f"/imports/{import_id}/report.html",
            }
        )
    items.sort(key=lambda item: item["imported_at"], reverse=True)
    return items


def _prob_bars(probabilities: dict, note: str) -> str:
    rows = []
    for label in ("胜", "平", "负"):
        p = probabilities.get(label)
        if p is None:
            continue
        pct = max(0.0, min(100.0, p * 100))
        cls = " is-draw" if label == "平" else (" is-away" if label == "负" else "")
        rows.append(
            f'<div class="prob-row{cls}"><span>{html.escape(label)}</span>'
            f'<span class="prob-track"><span class="prob-fill" style="display:block;width:{pct:.1f}%"></span></span>'
            f"<span>{p:.1%}</span></div>"
        )
    return (
        '<div class="prob-bars">' + "".join(rows) + "</div>"
        f'<span class="prob-note">{html.escape(note)}</span>'
    )


def _probability_summary(match: dict, model: dict | None = None) -> str:
    from app.probability import match_probabilities

    market = match_probabilities(match)["markets"].get("1x2")
    if not market and not model:
        return "—"
    blocks = []
    if market:
        market_probs = {
            label: outcome["probability"] for label, outcome in market["outcomes"].items()
        }
        blocks.append(_prob_bars(market_probs, "去水市场隐含概率（非独立模型）"))
    if model:
        sources = model.get("sources") or {}
        dc = sources.get("model_dc") or {}
        if dc:
            top = "、".join(
                f"{s['score']} {s['probability']:.1%}" for s in dc.get("top_scores", [])[:3]
            )
            blocks.append(
                _prob_bars(
                    dc["probabilities_1x2"],
                    f"自带模型 Dixon-Coles（λ {dc.get('lambda_home')}/{dc.get('lambda_away')}，"
                    f"训练 {dc.get('train_matches')} 场至 {dc.get('data_cutoff')}，"
                    f"降级 {dc.get('degradation_level')}；最可能比分 {top}；"
                    f"大2.5 {dc.get('over_2_5', 0):.1%}，双方进球 {dc.get('btts_yes', 0):.1%}）",
                )
            )
        elo = sources.get("model_elo") or {}
        if elo:
            blocks.append(
                _prob_bars(
                    elo["probabilities_1x2"],
                    f"Elo 视角（{elo.get('home_rating')} vs {elo.get('away_rating')}）",
                )
            )
        blended = model.get("blended") or {}
        if blended:
            weights = blended.get("weights") or {}
            weight_note = "、".join(f"{k} {v:.0%}" for k, v in weights.items())
            blocks.append(
                _prob_bars(
                    blended["probabilities_1x2"],
                    f"融合（权重明示：{weight_note}；市场主导）",
                )
            )
        if model.get("disagreement_note"):
            blocks.append(
                f'<span class="prob-note prob-warn">{html.escape(model["disagreement_note"])}</span>'
            )
    return '<div class="prob-stack">' + "".join(blocks) + "</div>"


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
    model_by_num: dict | None = None,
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
                _probability_summary(match, (model_by_num or {}).get(str(num))),
            )
        )
    intel_block = (
        f"<h2>补充材料（用户提供）</h2><pre>{html.escape(intel_text[:20000])}</pre>"
        if intel_text.strip()
        else ""
    )
    return (
        "<!DOCTYPE html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1,viewport-fit=cover\">"
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">"
        f"<title>{html.escape(title)}</title>"
        "<style>body{font-family:system-ui,-apple-system,'PingFang SC',sans-serif;margin:2rem auto;max-width:1100px;padding:0 1rem;line-height:1.6;background:#0a141d;color:#e9f2f3}"
        "h1{font-size:1.6rem}p{color:#97abb3}table{border-collapse:collapse;width:100%;background:#101e2a}"
        "td,th{border:1px solid rgba(148,196,205,.18);padding:.55rem .7rem;text-align:left;vertical-align:top}"
        "th{color:#2dd4bf}pre{white-space:pre-wrap;background:#071018;padding:1rem;border-radius:12px}"
        ".prob-bars{display:grid;gap:6px;min-width:210px}.prob-row{display:grid;grid-template-columns:2.6em 1fr 4em;gap:8px;align-items:center;font-size:13px}"
        ".prob-track{height:10px;border-radius:999px;background:rgba(148,196,205,.16);overflow:hidden}"
        ".prob-fill{height:100%;border-radius:999px;background:linear-gradient(90deg,#0e9f8f,#2dd4bf)}"
        ".prob-row.is-draw .prob-fill{background:linear-gradient(90deg,#64748b,#94a3b8)}"
        ".prob-row.is-away .prob-fill{background:linear-gradient(90deg,#2563eb,#60a5fa)}"
        ".prob-note{font-size:12px;color:#97abb3;display:block;margin:2px 0 8px}.prob-warn{color:#fbbf24}.prob-stack{display:grid;gap:4px}.table-wrap{overflow-x:auto;-webkit-overflow-scrolling:touch;border-radius:12px}"
        "@media(max-width:720px){body{margin:1rem auto;padding:0 .75rem}h1{font-size:1.3rem}table{font-size:13px;min-width:560px}td,th{padding:.45rem .5rem}.prob-bars{min-width:170px}}</style></head>"
        f"<body data-theme=\"{html.escape(theme)}\">"
        f"<h1>{html.escape(title)}</h1>"
        + (f"<p>{html.escape(source_note)}</p>" if source_note else "")
        + (f"<p>{html.escape(generated_note)}</p>" if generated_note else "")
        + "<div class=\"table-wrap\"><table><thead><tr><th>编号</th><th>主队</th><th>客队</th><th>市场数据（用户提供）</th><th>胜平负概率</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
        f"{intel_block}"
        "<p>本报告由用户自备数据在本地生成。模型概率只看历史数据，不知道伤停与临场变化；仅供研究/学习/娱乐，不构成投注建议，不承诺命中率或收益。</p>"
        "</body></html>"
    )
