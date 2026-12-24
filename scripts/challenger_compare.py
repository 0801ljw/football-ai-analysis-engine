"""Offline challenger comparison: in-house Dixon-Coles vs penaltyblog.

NOT part of the runtime. penaltyblog (MIT, (c) Martin Eastwood) is used
only in an isolated venv, pinned, for this comparison; see
docs/CHALLENGER.md. Run with the challenger venv's python:

    python scripts/challenger_compare.py

Generates the same synthetic league as tests/test_builtin_model.py
(seed 7, 8 teams, 4 rounds = 224 matches), fits both models on the
identical data, and reports the mean absolute difference of 1X2
probabilities over all ordered team pairs.
"""
from __future__ import annotations

import json
import math
import random
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.model_dc import MatchResult, fit_dixon_coles  # noqa: E402


def _pois(rng: random.Random, lam: float) -> int:
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def synthetic_results(n_teams: int = 8, rounds: int = 4, seed: int = 7):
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
                        home, away, _pois(rng, lam_h), _pois(rng, lam_a),
                    )
                )
                day += 1
    return teams, results


def main() -> int:
    try:
        import penaltyblog as pb
        from penaltyblog.models import DixonColesGoalModel
    except ImportError:
        print("penaltyblog not installed in this environment; "
              "run inside the isolated challenger venv (see docs/CHALLENGER.md)")
        return 2

    teams, results = synthetic_results()
    ours = fit_dixon_coles(results)

    challenger = DixonColesGoalModel(
        goals_home=[r.home_goals for r in results],
        goals_away=[r.away_goals for r in results],
        teams_home=[r.home for r in results],
        teams_away=[r.away for r in results],
    )
    challenger.fit()

    diffs, worst = [], None
    for home in teams:
        for away in teams:
            if home == away:
                continue
            raw = ours.predict(home, away)["probabilities_1x2"]
            o = {"home": raw["胜"], "draw": raw["平"], "away": raw["负"]}
            c = challenger.predict(home, away)
            # penaltyblog FootballProbabilityGrid: home_win/draw/away_win
            cp = {"home": c.home_win, "draw": c.draw, "away": c.away_win}
            for key in ("home", "draw", "away"):
                d = abs(o[key] - cp[key])
                diffs.append(d)
                if worst is None or d > worst[0]:
                    worst = (d, home, away, key, o[key], cp[key])

    report = {
        "penaltyblog_version": getattr(pb, "__version__", "unknown"),
        "matches": len(results),
        "pairs": len(teams) * (len(teams) - 1),
        "mean_abs_diff_1x2": round(sum(diffs) / len(diffs), 6),
        "max_abs_diff_1x2": round(max(diffs), 6),
        "worst": {
            "diff": round(worst[0], 6), "home": worst[1], "away": worst[2],
            "outcome": worst[3], "ours": round(worst[4], 6),
            "challenger": round(worst[5], 6),
        },
        "our_rho": ours.rho,
        "our_home_advantage": ours.home_advantage,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
