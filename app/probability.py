"""Market-implied probabilities via proportional de-vig (去水).

This is NOT an independent model: probabilities are derived solely from
user-supplied odds by removing the bookmaker margin proportionally
(normalising 1/odds). They describe what the supplied market implies,
nothing more, and must be labelled as such wherever shown.
"""
from __future__ import annotations

import math
from typing import Any

METHOD = "proportional_de_vig"
DISCLAIMER = (
    "概率为用户所供赔率去水后的市场隐含概率（比例归一法），"
    "非独立模型预测，不构成投注建议或收益承诺。"
)

# Markets whose outcomes form a mutually exclusive, exhaustive set.
# Values may be nested dicts (e.g. 让球 {"line": -1, "胜": ..}) — only
# plain numeric outcome maps are de-vigged.
_MARKET_ALIASES: dict[str, tuple[str, ...]] = {
    "1x2": ("胜平负", "spf", "1x2"),
    "handicap_1x2": ("让球胜平负", "让球", "handicap"),
    "total_goals": ("总进球", "total_goals"),
    "correct_score": ("比分波胆", "比分", "correct_score"),
    "half_full": ("半全场", "half_full"),
}


def _valid_odds(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    odds = float(value)
    if not math.isfinite(odds) or odds <= 1.0:
        return None
    return odds


def de_vig_market(outcomes: dict) -> dict | None:
    """De-vig one market's {label: odds} map; None if not usable."""
    if not isinstance(outcomes, dict) or len(outcomes) < 2:
        return None
    parsed: dict[str, float] = {}
    for label, value in outcomes.items():
        odds = _valid_odds(value)
        if odds is None:
            return None
        parsed[str(label)] = odds
    raw = {label: 1.0 / odds for label, odds in parsed.items()}
    overround = sum(raw.values())
    if overround <= 0:
        return None
    return {
        "method": METHOD,
        "overround": round(overround, 6),
        "margin": round(overround - 1.0, 6),
        "outcomes": {
            label: {
                "odds": parsed[label],
                "implied_raw": round(raw[label], 6),
                "probability": round(raw[label] / overround, 6),
            }
            for label in parsed
        },
    }


def match_probabilities(match: dict) -> dict:
    """Structured probabilities for every de-viggable market in a match."""
    markets: dict[str, dict] = {}
    if isinstance(match, dict):
        for market_id, aliases in _MARKET_ALIASES.items():
            for alias in aliases:
                if alias in match:
                    result = de_vig_market(match[alias])
                    if result is not None:
                        markets[market_id] = {"source_key": alias, **result}
                    break
    return {
        "method": METHOD,
        "independent_model": False,
        "disclaimer": DISCLAIMER,
        "markets": markets,
    }
