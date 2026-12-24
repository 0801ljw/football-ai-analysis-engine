"""Walk-forward backtest: expanding window, no future leakage.

Each prediction uses only matches played before it; the model refits
every `refit_every` predictions on data strictly before the current
match. Output carries the input hash and split points so a run can be
reproduced exactly. Metrics are per source with sample sizes; no
"must beat the market" threshold is imposed.
"""
from __future__ import annotations

from app.history_service import fit_bundle
from app.ledger import calibration_gate, probability_metrics
from app.model_dc import MatchResult, results_input_hash


def _outcome(result: MatchResult) -> str:
    if result.home_goals > result.away_goals:
        return "胜"
    if result.home_goals == result.away_goals:
        return "平"
    return "负"


def walk_forward_backtest(
    results: list[MatchResult],
    *,
    min_train: int = 60,
    refit_every: int = 20,
) -> dict:
    ordered = sorted(results, key=lambda r: (r.played_on, r.home, r.away))
    if len(ordered) <= min_train:
        return {
            "ok": False,
            "reason": f"历史赛果 {len(ordered)} 场，未超过回测最低训练量 {min_train} 场。",
            "train_matches": len(ordered),
            "input_hash": results_input_hash(ordered) if ordered else "",
        }
    settled: dict[str, list[tuple[dict, str]]] = {"model_dc": [], "model_elo": []}
    predictions: list[dict] = []
    bundle = None
    since_refit = refit_every
    for index in range(min_train, len(ordered)):
        if bundle is None or since_refit >= refit_every:
            bundle = fit_bundle(ordered[:index])
            since_refit = 0
        result = ordered[index]
        outcome = _outcome(result)
        dc_pred = bundle.dc.predict(result.home, result.away, result.neutral)
        elo_pred = bundle.elo.predict(result.home, result.away, result.neutral)
        settled["model_dc"].append((dc_pred["probabilities_1x2"], outcome))
        settled["model_elo"].append((elo_pred["probabilities_1x2"], outcome))
        predictions.append(
            {
                "date": result.played_on.isoformat(),
                "home": result.home,
                "away": result.away,
                "outcome": outcome,
                "model_dc": dc_pred["probabilities_1x2"],
                "model_elo": elo_pred["probabilities_1x2"],
                "train_matches": index,
                "data_cutoff": ordered[index - 1].played_on.isoformat(),
            }
        )
        since_refit += 1
    return {
        "ok": True,
        "input_hash": results_input_hash(ordered),
        "total_matches": len(ordered),
        "min_train": min_train,
        "refit_every": refit_every,
        "evaluated": len(predictions),
        "first_evaluated_date": predictions[0]["date"] if predictions else "",
        "last_evaluated_date": predictions[-1]["date"] if predictions else "",
        "by_source": {
            name: probability_metrics(pairs) for name, pairs in settled.items()
        },
        "calibration_gate": calibration_gate(settled["model_dc"]),
        "predictions": predictions,
        "note": "walk-forward 扩张窗：每场预测只用此前完赛数据；指标附样本量，不设必须打败市场门槛。",
    }
