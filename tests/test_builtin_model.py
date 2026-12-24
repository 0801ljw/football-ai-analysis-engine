"""Built-in model (C hybrid): grid, DC fit, Elo, ledger v2, backtest."""
from __future__ import annotations

import math
import random
from datetime import date, timedelta
from pathlib import Path

import pytest

from app.backtest import walk_forward_backtest
from app.history_service import (
    fit_bundle,
    import_history,
    load_bundle,
    parse_history_payload,
    synthetic_demo_bundle,
)
from app.import_service import import_odds_payload
from app.ledger import calibration_gate, calibration_stats, record_predictions, record_result, verify_chain
from app.model_dc import MatchResult, fit_dixon_coles
from app.model_elo import fit_elo
from app.model_grid import derive_markets, score_grid


def _synthetic_results(n_teams=8, rounds=4, seed=7):
    rng = random.Random(seed)
    teams = [f"队{i}" for i in range(n_teams)]
    strength = {t: (i - n_teams / 2) * 0.12 for i, t in enumerate(teams)}
    results, day = [], 0
    for _ in range(rounds):
        for home in teams:
            for away in teams:
                if home == away:
                    continue
                lam_h = math.exp(math.log(1.3) + strength[home] - strength[away] * 0.5 + 0.25)
                lam_a = math.exp(math.log(1.3) + strength[away] - strength[home] * 0.5)
                results.append(
                    MatchResult(
                        date(2026, 1, 1) + timedelta(days=day),
                        home,
                        away,
                        _pois(rng, lam_h),
                        _pois(rng, lam_a),
                    )
                )
                day += 1
    return results


def _pois(rng, lam):
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def test_grid_markets_consistent():
    markets = derive_markets(1.6, 1.1, rho=-0.08)
    assert abs(sum(markets["probabilities_1x2"].values()) - 1) < 1e-5
    assert abs(markets["over_2_5"] + markets["under_2_5"] - 1) < 1e-6
    assert abs(markets["btts_yes"] + markets["btts_no"] - 1) < 1e-6
    grid = score_grid(1.6, 1.1, -0.08)["grid"]
    manual_home = sum(p for (h, a), p in grid.items() if h > a)
    assert abs(manual_home - markets["probabilities_1x2"]["胜"]) < 1e-6
    assert markets["top_scores"][0]["probability"] >= markets["top_scores"][-1]["probability"]


def test_grid_rejects_bad_lambda():
    with pytest.raises(ValueError):
        derive_markets(0, 1.0)
    with pytest.raises(ValueError):
        derive_markets(float("nan"), 1.0)


def test_dc_fit_recovers_strength_order_and_is_deterministic():
    results = _synthetic_results()
    model_a = fit_dixon_coles(results)
    model_b = fit_dixon_coles(results)
    assert model_a.params_hash() == model_b.params_hash()
    assert model_a.attack["队7"] > model_a.attack["队0"]
    assert abs(sum(model_a.attack.values())) < 1e-6
    pred = model_a.predict("队7", "队0")
    assert pred["probabilities_1x2"]["胜"] > pred["probabilities_1x2"]["负"]
    assert pred["degradation_level"] == "L0"
    assert pred["model_version"] and pred["input_hash"] and pred["data_cutoff"]


def test_dc_unseen_team_degrades_not_raises():
    model = fit_dixon_coles(_synthetic_results())
    pred = model.predict("从未见过队", "队3")
    assert pred["degradation_level"] == "L2"
    assert abs(sum(pred["probabilities_1x2"].values()) - 1) < 1e-5


def test_elo_orders_stronger_team_higher():
    elo = fit_elo(_synthetic_results())
    assert elo.rating("队7") > elo.rating("队0")
    pred = elo.predict("队7", "队0")
    assert pred["probabilities_1x2"]["胜"] > pred["probabilities_1x2"]["负"]
    unseen = elo.predict("新队", "队0")
    assert unseen["degradation_level"] == "L2" and unseen["home_rating"] == 1500.0


def test_history_parse_rejects_bad_rows_with_line_numbers():
    payload = {
        "results": [
            {"date": "2026-08-01", "home": "甲", "away": "乙", "home_goals": 2, "away_goals": 1},
            {"date": "bad", "home": "甲", "away": "乙", "home_goals": 2, "away_goals": 1},
            {"date": "2026-08-02", "home": "甲", "away": "甲", "home_goals": -1, "away_goals": 0},
        ]
    }
    with pytest.raises(ValueError) as exc:
        parse_history_payload(payload)
    assert "第 2 行" in str(exc.value)


def test_history_import_persists_bundle(tmp_path: Path):
    results = _synthetic_results(rounds=1)
    payload = {
        "results": [
            {
                "date": r.played_on.isoformat(),
                "home": r.home,
                "away": r.away,
                "home_goals": r.home_goals,
                "away_goals": r.away_goals,
            }
            for r in results
        ]
    }
    with pytest.raises(ValueError):
        import_history(payload, source_declaration=" ", model_root=tmp_path)
    status = import_history(payload, source_declaration="本人整理", model_root=tmp_path)
    assert status["available"] and status["train_matches"] == len(results)
    bundle = load_bundle(tmp_path)
    assert bundle is not None and bundle.dc.train_matches == len(results)


def test_blend_weights_market_dominant_and_shown():
    bundle = fit_bundle(_synthetic_results())
    prediction = bundle.predict_match("队7", "队0", {"胜": 0.5, "平": 0.3, "负": 0.2})
    weights = prediction["blended"]["weights"]
    assert weights == {"market_devig": 0.7, "model_dc": 0.2, "model_elo": 0.1}
    assert abs(sum(prediction["blended"]["probabilities_1x2"].values()) - 1) < 1e-5
    assert prediction["independent_model"] is True


def test_ledger_v2_freezes_multi_source(tmp_path: Path):
    bundle = synthetic_demo_bundle()
    payload = {
        "matches": {
            "001": {"主队": "示例主队", "客队": "示例客队", "胜平负": {"胜": 2.0, "平": 3.2, "负": 3.6}}
        }
    }
    result = import_odds_payload(
        payload,
        source_declaration="合成样例",
        imports_root=tmp_path / "imports",
        ledger_path=tmp_path / "ledger.jsonl",
        model_bundle=bundle,
    )
    match = result["prediction"]["matches"][0]
    assert match["model"]["sources"]["model_dc"]["probabilities_1x2"]
    report_html = (tmp_path / "imports" / result["import_id"] / "report.html").read_text(encoding="utf-8")
    assert "Dixon-Coles" in report_html and "融合（权重明示" in report_html
    assert "不构成投注建议" in report_html
    assert verify_chain(tmp_path / "ledger.jsonl")
    prediction_id = result["ledger_prediction_ids"][0]
    record_result(tmp_path / "ledger.jsonl", prediction_id=prediction_id, outcome="胜", score="2-1")
    stats = calibration_stats(tmp_path / "ledger.jsonl")
    assert stats["schema_version"] == "2"
    assert set(stats["by_source"]) >= {"market_devig", "model_dc", "model_elo", "blended"}
    for source_stats in stats["by_source"].values():
        assert source_stats["rps"] is not None and source_stats["ece"] is not None
    assert stats["calibration_gate"]["enabled"] is False  # n=1 < 100


def test_calibration_gate_requires_sample_and_significance():
    settled = [({"胜": 0.6, "平": 0.25, "负": 0.15}, "胜")] * 50
    assert calibration_gate(settled)["eligible"] is False
    settled = [({"胜": 0.99, "平": 0.005, "负": 0.005}, "负")] * 150
    gate = calibration_gate(settled)
    assert gate["eligible"] is True and gate["enabled"] is True


def test_walk_forward_no_leakage():
    results = _synthetic_results(rounds=3)
    report = walk_forward_backtest(results, min_train=80, refit_every=25)
    assert report["ok"] and report["evaluated"] == len(results) - 80
    assert report["by_source"]["model_dc"]["log_loss"] is not None
    tampered = list(results)
    last = tampered[-1]
    tampered[-1] = MatchResult(last.played_on, last.home, last.away, 9, 0)
    report2 = walk_forward_backtest(tampered, min_train=80, refit_every=25)
    # Tampering the final result must not change earlier predictions.
    assert report["predictions"][:-1] == report2["predictions"][:-1]


def test_demo_bundle_predicts_demo_teams():
    bundle = synthetic_demo_bundle()
    prediction = bundle.predict_match("示例主队", "示例客队", {"胜": 0.45, "平": 0.28, "负": 0.27})
    assert prediction["degradation_level"] == "L0"
    assert prediction["sources"]["model_dc"]["train_matches"] > 100
