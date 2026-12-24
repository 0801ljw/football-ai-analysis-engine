"""User-supplied historical results import + fitted model bundle.

No fetching: history only enters through explicit user import with a
source declaration (a record, not a rights grant). Bad rows reject the
whole import with row numbers; nothing is silently fixed or dropped.
The fitted Dixon-Coles + Elo bundle is persisted under runs/model/ so
odds imports can attach model probabilities without refitting.
"""
from __future__ import annotations

import json
import math
import random
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from app.model_dc import DixonColesModel, MatchResult, fit_dixon_coles, results_input_hash
from app.model_elo import EloModel, fit_elo

MAX_HISTORY_ROWS = 20000
MAX_HISTORY_BYTES = 5_000_000
HISTORY_SCHEMA_VERSION = "1"

# Blend weights: market-dominant by default, always shown in the report.
BLEND_WEIGHTS = {"market_devig": 0.70, "model_dc": 0.20, "model_elo": 0.10}
MODEL_DISCLAIMER = (
    "模型概率由用户导入的历史赛果拟合（Dixon-Coles + Elo），只看历史数据，"
    "不知道伤停与临场变化；仅供研究/学习/娱乐，非投注建议，不承诺命中率。"
)


def _parse_row(row, index: int) -> MatchResult:
    def fail(msg: str) -> ValueError:
        return ValueError(f"第 {index + 1} 行：{msg}")

    if not isinstance(row, dict):
        raise fail("必须是 JSON 对象")
    raw_date = row.get("date") or row.get("日期")
    home = row.get("home") or row.get("主队")
    away = row.get("away") or row.get("客队")
    home_goals = row.get("home_goals", row.get("主队进球"))
    away_goals = row.get("away_goals", row.get("客队进球"))
    if not isinstance(home, str) or not home.strip():
        raise fail("home/主队 必填")
    if not isinstance(away, str) or not away.strip():
        raise fail("away/客队 必填")
    if home.strip() == away.strip():
        raise fail("主客队不能相同")
    try:
        played_on = date.fromisoformat(str(raw_date)[:10])
    except (TypeError, ValueError):
        raise fail("date/日期 必须是 YYYY-MM-DD") from None
    for label, goals in (("home_goals/主队进球", home_goals), ("away_goals/客队进球", away_goals)):
        if isinstance(goals, bool) or not isinstance(goals, int) or not (0 <= goals <= 20):
            raise fail(f"{label} 必须是 0-20 的整数")
    return MatchResult(
        played_on=played_on,
        home=home.strip(),
        away=away.strip(),
        home_goals=home_goals,
        away_goals=away_goals,
        league=str(row.get("league") or row.get("赛事") or "")[:100],
        neutral=bool(row.get("neutral") or row.get("中立场") or False),
    )


def parse_history_payload(payload) -> list[MatchResult]:
    rows = payload.get("results") if isinstance(payload, dict) else payload
    if not isinstance(rows, list) or not rows:
        raise ValueError("历史赛果必须是 {\"results\": [...]} 且非空")
    if len(rows) > MAX_HISTORY_ROWS:
        raise ValueError(f"历史赛果过多（上限 {MAX_HISTORY_ROWS} 场）")
    encoded = json.dumps(rows, ensure_ascii=False).encode("utf-8")
    if len(encoded) > MAX_HISTORY_BYTES:
        raise ValueError("历史赛果文件过大（上限 5MB）")
    errors: list[str] = []
    results: list[MatchResult] = []
    for index, row in enumerate(rows):
        try:
            results.append(_parse_row(row, index))
        except ValueError as exc:
            errors.append(str(exc))
            if len(errors) >= 10:
                break
    if errors:
        raise ValueError("历史赛果校验失败：" + "；".join(errors))
    return sorted(results, key=lambda r: (r.played_on, r.home, r.away))


class ModelBundle:
    """Fitted DC + Elo pair with shared provenance."""

    def __init__(self, dc: DixonColesModel, elo: EloModel, source_declaration: str = ""):
        self.dc = dc
        self.elo = elo
        self.source_declaration = source_declaration

    def status(self) -> dict:
        return {
            "available": True,
            "train_matches": self.dc.train_matches,
            "teams": len(self.dc.attack),
            "data_cutoff": self.dc.data_cutoff,
            "input_hash": self.dc.input_hash,
            "source_declaration": self.source_declaration,
            "dc": {
                "model_version": self.dc.model_version,
                "params_hash": self.dc.params_hash(),
                "rho": self.dc.rho,
                "home_advantage": round(self.dc.home_advantage, 4),
            },
            "elo": {
                "model_version": self.elo.model_version,
                "params_hash": self.elo.params_hash(),
            },
            "blend_weights": BLEND_WEIGHTS,
            "disclaimer": MODEL_DISCLAIMER,
        }

    def predict_match(self, home: str, away: str, market_probabilities: dict | None) -> dict:
        dc_pred = self.dc.predict(home, away)
        elo_pred = self.elo.predict(home, away)
        sources: dict[str, dict] = {}
        if market_probabilities:
            sources["market_devig"] = {"probabilities_1x2": market_probabilities}
        sources["model_dc"] = dc_pred
        sources["model_elo"] = elo_pred
        weights = {k: BLEND_WEIGHTS[k] for k in sources}
        total_weight = sum(weights.values())
        effective = {k: round(w / total_weight, 4) for k, w in weights.items()}
        blended = {
            label: round(
                sum(
                    effective[src] * sources[src]["probabilities_1x2"].get(label, 0.0)
                    for src in sources
                ),
                6,
            )
            for label in ("胜", "平", "负")
        }
        # Largest pairwise disagreement across sources, in percentage points.
        disagreement = 0.0
        for label in ("胜", "平", "负"):
            values = [sources[src]["probabilities_1x2"].get(label, 0.0) for src in sources]
            disagreement = max(disagreement, (max(values) - min(values)) * 100)
        return {
            "independent_model": True,
            "sources": sources,
            "blended": {
                "probabilities_1x2": blended,
                "weights": effective,
                "note": "融合权重明示：市场主导，模型为辅；权重为设定值，待账本校准裁决。",
            },
            "disagreement_pp": round(disagreement, 1),
            "disagreement_note": (
                f"三源最大分歧 {disagreement:.1f} 个百分点，方向不一致时以分歧本身为信息，勿只看融合值。"
                if disagreement > 15
                else ""
            ),
            "degradation_level": dc_pred["degradation_level"],
            "disclaimer": MODEL_DISCLAIMER,
        }


def fit_bundle(results: list[MatchResult], source_declaration: str = "") -> ModelBundle:
    return ModelBundle(fit_dixon_coles(results), fit_elo(results), source_declaration)


def import_history(
    payload,
    *,
    source_declaration: str,
    model_root: Path,
) -> dict:
    if not source_declaration.strip():
        raise ValueError("source_declaration is required")
    results = parse_history_payload(payload)
    bundle = fit_bundle(results, source_declaration.strip())
    model_root = Path(model_root)
    model_root.mkdir(parents=True, exist_ok=True)
    (model_root / "history.json").write_text(
        json.dumps(
            {
                "schema_version": HISTORY_SCHEMA_VERSION,
                "source_declaration": source_declaration.strip(),
                "imported_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "input_hash": results_input_hash(results),
                "results": [
                    {
                        "date": r.played_on.isoformat(),
                        "home": r.home,
                        "away": r.away,
                        "home_goals": r.home_goals,
                        "away_goals": r.away_goals,
                        "league": r.league,
                        "neutral": r.neutral,
                    }
                    for r in results
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (model_root / "bundle.json").write_text(
        json.dumps(
            {
                "dc": bundle.dc.to_dict(),
                "elo": bundle.elo.to_dict(),
                "source_declaration": bundle.source_declaration,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return bundle.status()


def load_bundle(model_root: Path) -> ModelBundle | None:
    path = Path(model_root) / "bundle.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return ModelBundle(
            DixonColesModel.from_dict(data["dc"]),
            EloModel.from_dict(data["elo"]),
            str(data.get("source_declaration", "")),
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None


def load_history_results(model_root: Path) -> list[MatchResult]:
    path = Path(model_root) / "history.json"
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return parse_history_payload({"results": data.get("results", [])})
    except (OSError, ValueError):
        return []


def synthetic_demo_bundle() -> ModelBundle:
    """Deterministic synthetic history so Demo shows real model output.

    Teams and strengths are invented; labelled synthetic everywhere.
    """
    strengths = {
        "示例主队": (0.45, 0.30),
        "示例客队": (-0.10, -0.05),
        "样例城队": (0.35, 0.20),
        "样例联队": (-0.25, -0.20),
        "演示竞技": (0.05, 0.10),
        "演示流浪者": (0.00, 0.00),
        "合成甲队": (0.20, 0.15),
        "合成乙队": (-0.35, -0.30),
    }
    rng = random.Random(20261224)
    teams = list(strengths)
    results: list[MatchResult] = []
    start = date(2026, 8, 1)
    day = 0
    for _round in range(6):
        for home in teams:
            for away in teams:
                if home == away:
                    continue
                lam_home = math.exp(math.log(1.3) + strengths[home][0] - strengths[away][1] + 0.25)
                lam_away = math.exp(math.log(1.3) + strengths[away][0] - strengths[home][1])
                results.append(
                    MatchResult(
                        played_on=start + timedelta(days=day),
                        home=home,
                        away=away,
                        home_goals=_poisson_sample(rng, lam_home),
                        away_goals=_poisson_sample(rng, lam_away),
                        league="合成联赛",
                    )
                )
                day += 1
    return fit_bundle(results, "合成样例历史（非真实赛事数据）")


def _poisson_sample(rng: random.Random, lam: float) -> int:
    limit = math.exp(-lam)
    k, p = 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1
