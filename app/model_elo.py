"""Elo ratings as an independent second view, pure standard library.

Our own parameters (documented in docs/MODEL.md): start 1500, K=20,
home advantage 60 rating points, goal-difference multiplier
1 + 0.25 * (|gd| - 1) capped at 2. Elo -> expected goals: total goals
base is the training average; the home share follows the expected
score E via share = 0.5 + 0.45 * (E - 0.5), lambdas clamped to
[0.15, 4.5]. Probabilities come from the shared score grid (rho=0).
Unseen teams start at 1500 with a degradation flag, never an error.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field

from app.model_dc import MatchResult, results_input_hash
from app.model_grid import derive_markets

MODEL_VERSION = "elo-1.0.0"
START_RATING = 1500.0
K_FACTOR = 20.0
HOME_ADVANTAGE_POINTS = 60.0


@dataclass
class EloModel:
    ratings: dict[str, float] = field(default_factory=dict)
    matches_played: dict[str, int] = field(default_factory=dict)
    avg_total_goals: float = 2.6
    train_matches: int = 0
    data_cutoff: str = ""
    input_hash: str = ""
    model_version: str = MODEL_VERSION

    def rating(self, team: str) -> float:
        return self.ratings.get(team, START_RATING)

    def params_hash(self) -> str:
        canonical = json.dumps(
            {
                "ratings": {k: round(v, 6) for k, v in sorted(self.ratings.items())},
                "avg_total_goals": round(self.avg_total_goals, 6),
                "version": self.model_version,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def expected_score(self, home: str, away: str, neutral: bool = False) -> float:
        diff = self.rating(home) - self.rating(away) + (0.0 if neutral else HOME_ADVANTAGE_POINTS)
        return 1.0 / (1.0 + 10 ** (-diff / 400.0))

    def predict(self, home: str, away: str, neutral: bool = False) -> dict:
        expected = self.expected_score(home, away, neutral)
        share = 0.5 + 0.45 * (expected - 0.5)
        lam_home = min(4.5, max(0.15, self.avg_total_goals * share))
        lam_away = min(4.5, max(0.15, self.avg_total_goals * (1.0 - share)))
        counts = [self.matches_played.get(home, 0), self.matches_played.get(away, 0)]
        level = "L2" if min(counts) == 0 else ("L1" if min(counts) < 5 else "L0")
        return {
            **derive_markets(lam_home, lam_away, rho=0.0),
            "source": "model_elo",
            "model_version": self.model_version,
            "params_hash": self.params_hash(),
            "input_hash": self.input_hash,
            "data_cutoff": self.data_cutoff,
            "train_matches": self.train_matches,
            "degradation_level": level,
            "home_rating": round(self.rating(home), 1),
            "away_rating": round(self.rating(away), 1),
            "home_matches_seen": counts[0],
            "away_matches_seen": counts[1],
        }

    def to_dict(self) -> dict:
        return {
            "ratings": self.ratings,
            "matches_played": self.matches_played,
            "avg_total_goals": self.avg_total_goals,
            "train_matches": self.train_matches,
            "data_cutoff": self.data_cutoff,
            "input_hash": self.input_hash,
            "model_version": self.model_version,
            "params_hash": self.params_hash(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "EloModel":
        return cls(
            ratings={k: float(v) for k, v in data.get("ratings", {}).items()},
            matches_played={k: int(v) for k, v in data.get("matches_played", {}).items()},
            avg_total_goals=float(data.get("avg_total_goals", 2.6)),
            train_matches=int(data.get("train_matches", 0)),
            data_cutoff=str(data.get("data_cutoff", "")),
            input_hash=str(data.get("input_hash", "")),
            model_version=str(data.get("model_version", MODEL_VERSION)),
        )


def fit_elo(results: list[MatchResult]) -> EloModel:
    if not results:
        raise ValueError("no historical results to fit")
    ordered = sorted(results, key=lambda r: (r.played_on, r.home, r.away))
    model = EloModel(
        train_matches=len(ordered),
        data_cutoff=ordered[-1].played_on.isoformat(),
        input_hash=results_input_hash(ordered),
        avg_total_goals=sum(r.home_goals + r.away_goals for r in ordered) / len(ordered),
    )
    for r in ordered:
        expected = model.expected_score(r.home, r.away, r.neutral)
        actual = 1.0 if r.home_goals > r.away_goals else (0.5 if r.home_goals == r.away_goals else 0.0)
        gd = abs(r.home_goals - r.away_goals)
        multiplier = min(2.0, 1.0 + 0.25 * max(0, gd - 1)) if gd else 1.0
        delta = K_FACTOR * multiplier * (actual - expected)
        model.ratings[r.home] = model.rating(r.home) + delta
        model.ratings[r.away] = model.rating(r.away) - delta
        model.matches_played[r.home] = model.matches_played.get(r.home, 0) + 1
        model.matches_played[r.away] = model.matches_played.get(r.away, 0) + 1
    if not math.isfinite(model.avg_total_goals) or model.avg_total_goals <= 0:
        model.avg_total_goals = 2.6
    return model
