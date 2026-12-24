"""Score probability grid — single source of truth for derived markets.

All market probabilities (1X2, over/under, BTTS, most likely scores)
are derived by summing cells of one Dixon-Coles-adjusted Poisson grid,
so they are internally consistent by construction. Pure standard library.
"""
from __future__ import annotations

import math

MAX_GOALS = 10
OUTCOMES_1X2 = ("胜", "平", "负")


def _poisson_pmf(k: int, lam: float) -> float:
    return math.exp(-lam + k * math.log(lam) - math.lgamma(k + 1))


def tau(home_goals: int, away_goals: int, lam_home: float, lam_away: float, rho: float) -> float:
    """Dixon-Coles low-score correction factor (published academic model)."""
    if home_goals == 0 and away_goals == 0:
        return 1.0 - lam_home * lam_away * rho
    if home_goals == 1 and away_goals == 0:
        return 1.0 + lam_away * rho
    if home_goals == 0 and away_goals == 1:
        return 1.0 + lam_home * rho
    if home_goals == 1 and away_goals == 1:
        return 1.0 - rho
    return 1.0


def score_grid(
    lam_home: float,
    lam_away: float,
    rho: float = 0.0,
    max_goals: int = MAX_GOALS,
) -> dict:
    """Return normalised grid plus tail mass; raises on invalid input."""
    for lam in (lam_home, lam_away):
        if not math.isfinite(lam) or lam <= 0:
            raise ValueError("lambda must be positive and finite")
    cells: dict[tuple[int, int], float] = {}
    total = 0.0
    for h in range(max_goals + 1):
        ph = _poisson_pmf(h, lam_home)
        for a in range(max_goals + 1):
            p = ph * _poisson_pmf(a, lam_away) * tau(h, a, lam_home, lam_away, rho)
            if p < 0:
                raise ValueError("negative cell probability (rho out of range)")
            cells[(h, a)] = p
            total += p
    if total <= 0:
        raise ValueError("grid total must be positive")
    tail = max(0.0, 1.0 - total)
    grid = {key: value / total for key, value in cells.items()}
    return {"grid": grid, "tail_probability": round(tail, 8), "max_goals": max_goals}


def derive_markets(lam_home: float, lam_away: float, rho: float = 0.0) -> dict:
    """Derive every market from the grid; probabilities sum to 1."""
    built = score_grid(lam_home, lam_away, rho)
    grid = built["grid"]
    p_home = sum(p for (h, a), p in grid.items() if h > a)
    p_draw = sum(p for (h, a), p in grid.items() if h == a)
    p_away = sum(p for (h, a), p in grid.items() if h < a)
    over_25 = sum(p for (h, a), p in grid.items() if h + a >= 3)
    btts = sum(p for (h, a), p in grid.items() if h >= 1 and a >= 1)
    top_scores = sorted(grid.items(), key=lambda item: item[1], reverse=True)[:5]
    result = {
        "lambda_home": round(lam_home, 4),
        "lambda_away": round(lam_away, 4),
        "rho": rho,
        "probabilities_1x2": {
            "胜": round(p_home, 6),
            "平": round(p_draw, 6),
            "负": round(p_away, 6),
        },
        "over_2_5": round(over_25, 6),
        "under_2_5": round(1.0 - over_25, 6),
        "btts_yes": round(btts, 6),
        "btts_no": round(1.0 - btts, 6),
        "top_scores": [
            {"score": f"{h}-{a}", "probability": round(p, 6)} for (h, a), p in top_scores
        ],
        "tail_probability": built["tail_probability"],
    }
    total_1x2 = sum(result["probabilities_1x2"].values())
    if abs(total_1x2 - 1.0) > 1e-5:
        raise ValueError("1X2 probabilities do not sum to 1")
    return result
