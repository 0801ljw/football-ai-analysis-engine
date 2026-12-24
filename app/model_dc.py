"""Dixon-Coles maximum-likelihood fit, pure standard library.

Model (sign convention fixed here):
    log lambda_home = mu + attack[home] - defence[away] + home_advantage
    log lambda_away = mu + attack[away] - defence[home]
(higher defence = stronger defence = fewer goals conceded).
Neutral-venue matches drop the home_advantage term.

Fitting: Adam gradient ascent on the weighted Poisson log-likelihood
with Dixon-Coles tau correction, ridge priors on attack/defence
(shrinkage = cold-start fallback), time-decay weights
w = exp(-xi * days_ago). rho is chosen by profile likelihood over a
grid, then parameters are refit with rho fixed. Unseen teams get
attack = defence = 0 (league average) and a degradation flag instead
of an exception. Deterministic: same input, same output.

Parameters (xi, ridge, rho grid) are our own choices, documented in
docs/MODEL.md; no third-party code or tuned values are copied.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from datetime import date

from app.model_grid import derive_markets, tau

MODEL_VERSION = "dc-1.0.0"
XI_PER_DAY = 0.002  # time decay, ~347-day half-life; our choice
RIDGE = 2.0  # prior precision on attack/defence (shrinkage)
RHO_GRID = [round(-0.20 + 0.01 * i, 2) for i in range(31)]  # -0.20..0.10
LAMBDA_MIN, LAMBDA_MAX = 0.05, 6.0


@dataclass
class MatchResult:
    played_on: date
    home: str
    away: str
    home_goals: int
    away_goals: int
    league: str = ""
    neutral: bool = False


@dataclass
class DixonColesModel:
    mu: float
    home_advantage: float
    rho: float
    attack: dict[str, float] = field(default_factory=dict)
    defence: dict[str, float] = field(default_factory=dict)
    matches_played: dict[str, int] = field(default_factory=dict)
    train_matches: int = 0
    data_cutoff: str = ""
    input_hash: str = ""
    model_version: str = MODEL_VERSION

    def params_hash(self) -> str:
        canonical = json.dumps(
            {
                "mu": round(self.mu, 8),
                "home_advantage": round(self.home_advantage, 8),
                "rho": self.rho,
                "attack": {k: round(v, 8) for k, v in sorted(self.attack.items())},
                "defence": {k: round(v, 8) for k, v in sorted(self.defence.items())},
                "version": self.model_version,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def degradation_level(self, home: str, away: str) -> str:
        """L0 full, L1 small-sample shrinkage, L2 unseen team (league avg)."""
        counts = [self.matches_played.get(home, 0), self.matches_played.get(away, 0)]
        if min(counts) == 0:
            return "L2"
        if min(counts) < 5:
            return "L1"
        return "L0"

    def lambdas(self, home: str, away: str, neutral: bool = False) -> tuple[float, float]:
        log_home = (
            self.mu
            + self.attack.get(home, 0.0)
            - self.defence.get(away, 0.0)
            + (0.0 if neutral else self.home_advantage)
        )
        log_away = self.mu + self.attack.get(away, 0.0) - self.defence.get(home, 0.0)
        return (
            min(LAMBDA_MAX, max(LAMBDA_MIN, math.exp(log_home))),
            min(LAMBDA_MAX, max(LAMBDA_MIN, math.exp(log_away))),
        )

    def predict(self, home: str, away: str, neutral: bool = False) -> dict:
        lam_home, lam_away = self.lambdas(home, away, neutral)
        markets = derive_markets(lam_home, lam_away, self.rho)
        return {
            **markets,
            "source": "model_dc",
            "model_version": self.model_version,
            "params_hash": self.params_hash(),
            "input_hash": self.input_hash,
            "data_cutoff": self.data_cutoff,
            "train_matches": self.train_matches,
            "degradation_level": self.degradation_level(home, away),
            "home_matches_seen": self.matches_played.get(home, 0),
            "away_matches_seen": self.matches_played.get(away, 0),
        }

    def to_dict(self) -> dict:
        return {
            "mu": self.mu,
            "home_advantage": self.home_advantage,
            "rho": self.rho,
            "attack": self.attack,
            "defence": self.defence,
            "matches_played": self.matches_played,
            "train_matches": self.train_matches,
            "data_cutoff": self.data_cutoff,
            "input_hash": self.input_hash,
            "model_version": self.model_version,
            "params_hash": self.params_hash(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "DixonColesModel":
        return cls(
            mu=float(data["mu"]),
            home_advantage=float(data["home_advantage"]),
            rho=float(data["rho"]),
            attack={k: float(v) for k, v in data.get("attack", {}).items()},
            defence={k: float(v) for k, v in data.get("defence", {}).items()},
            matches_played={k: int(v) for k, v in data.get("matches_played", {}).items()},
            train_matches=int(data.get("train_matches", 0)),
            data_cutoff=str(data.get("data_cutoff", "")),
            input_hash=str(data.get("input_hash", "")),
            model_version=str(data.get("model_version", MODEL_VERSION)),
        )


def results_input_hash(results: list[MatchResult]) -> str:
    canonical = json.dumps(
        [
            [r.played_on.isoformat(), r.home, r.away, r.home_goals, r.away_goals, r.neutral]
            for r in results
        ],
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _log_likelihood_and_grad(params, teams, index, data, rho):
    """data rows: (home_idx, away_idx, home_goals, away_goals, weight, neutral)."""
    n = len(teams)
    mu, home_adv = params[0], params[1]
    attack = params[2 : 2 + n]
    defence = params[2 + n : 2 + 2 * n]
    grad = [0.0] * len(params)
    ll = 0.0
    for hi, ai, hg, ag, w, neutral in data:
        log_lh = mu + attack[hi] - defence[ai] + (0.0 if neutral else home_adv)
        log_la = mu + attack[ai] - defence[hi]
        lh, la = math.exp(log_lh), math.exp(log_la)
        t = tau(hg, ag, lh, la, rho)
        if t <= 0:
            t = 1e-9
        ll += w * (
            hg * log_lh - lh - math.lgamma(hg + 1)
            + ag * log_la - la - math.lgamma(ag + 1)
            + math.log(t)
        )
        # d log tau / d lambda, only low-score cells are affected.
        dtau_dlh = dtau_dla = 0.0
        if hg == 0 and ag == 0:
            dtau_dlh, dtau_dla = -la * rho, -lh * rho
        elif hg == 1 and ag == 0:
            dtau_dla = rho
        elif hg == 0 and ag == 1:
            dtau_dlh = rho
        g_home = w * (hg - lh + lh * dtau_dlh / t)
        g_away = w * (ag - la + la * dtau_dla / t)
        grad[0] += g_home + g_away
        if not neutral:
            grad[1] += g_home
        grad[2 + hi] += g_home
        grad[2 + n + ai] -= g_home
        grad[2 + ai] += g_away
        grad[2 + n + hi] -= g_away
    # Ridge priors (shrinkage / cold start) and weak priors on mu/home.
    for i in range(n):
        ll -= 0.5 * RIDGE * (attack[i] ** 2 + defence[i] ** 2)
        grad[2 + i] -= RIDGE * attack[i]
        grad[2 + n + i] -= RIDGE * defence[i]
    ll -= 0.5 * 0.1 * (mu - math.log(1.3)) ** 2 + 0.5 * 0.5 * home_adv**2
    grad[0] -= 0.1 * (mu - math.log(1.3))
    grad[1] -= 0.5 * home_adv
    return ll, grad


def _adam(params, teams, index, data, rho, iterations=600, lr=0.05):
    m = [0.0] * len(params)
    v = [0.0] * len(params)
    beta1, beta2, eps = 0.9, 0.999, 1e-8
    scale = max(1.0, sum(row[4] for row in data))
    for step in range(1, iterations + 1):
        _, grad = _log_likelihood_and_grad(params, teams, index, data, rho)
        for i in range(len(params)):
            g = grad[i] / scale
            m[i] = beta1 * m[i] + (1 - beta1) * g
            v[i] = beta2 * v[i] + (1 - beta2) * g * g
            m_hat = m[i] / (1 - beta1**step)
            v_hat = v[i] / (1 - beta2**step)
            params[i] += lr * m_hat / (math.sqrt(v_hat) + eps)
    return params


def fit_dixon_coles(results: list[MatchResult], xi: float = XI_PER_DAY) -> DixonColesModel:
    if not results:
        raise ValueError("no historical results to fit")
    ordered = sorted(results, key=lambda r: (r.played_on, r.home, r.away))
    teams = sorted({r.home for r in ordered} | {r.away for r in ordered})
    index = {team: i for i, team in enumerate(teams)}
    cutoff = ordered[-1].played_on
    data = [
        (
            index[r.home],
            index[r.away],
            r.home_goals,
            r.away_goals,
            math.exp(-xi * (cutoff - r.played_on).days),
            r.neutral,
        )
        for r in ordered
    ]
    n = len(teams)
    params = [math.log(1.3), 0.25] + [0.0] * (2 * n)
    params = _adam(params, teams, index, data, rho=0.0)
    # Profile likelihood for rho, then refit with rho fixed.
    best_rho, best_ll = 0.0, None
    for rho in RHO_GRID:
        ll, _ = _log_likelihood_and_grad(params, teams, index, data, rho)
        if best_ll is None or ll > best_ll:
            best_rho, best_ll = rho, ll
    if best_rho != 0.0:
        params = _adam(params, teams, index, data, rho=best_rho, iterations=300, lr=0.02)
    attack = {team: params[2 + i] for i, team in enumerate(teams)}
    defence = {team: params[2 + n + i] for i, team in enumerate(teams)}
    # Identifiability: centre attack (mu absorbs the shift).
    mean_attack = sum(attack.values()) / n
    attack = {team: value - mean_attack for team, value in attack.items()}
    matches_played: dict[str, int] = {}
    for r in ordered:
        matches_played[r.home] = matches_played.get(r.home, 0) + 1
        matches_played[r.away] = matches_played.get(r.away, 0) + 1
    return DixonColesModel(
        mu=params[0] + mean_attack,
        home_advantage=params[1],
        rho=best_rho,
        attack=attack,
        defence=defence,
        matches_played=matches_played,
        train_matches=len(ordered),
        data_cutoff=cutoff.isoformat(),
        input_hash=results_input_hash(ordered),
    )
