"""Append-only settlement ledger (结算账本).

Events are appended as JSON lines and never rewritten or deleted;
each line carries a SHA-256 hash chained to the previous line so
tampering is detectable. Corrections, if ever needed, must be new
events — history is not edited.

Calibration statistics always report the settled sample size and
refuse to present small samples as evidence of accuracy.
"""
from __future__ import annotations

import hashlib
import json
import math
import secrets
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

LEDGER_SCHEMA_VERSION = "2"
MIN_SAMPLE_FOR_CLAIM = 100


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _line_hash(prev_hash: str, event: dict) -> str:
    canonical = json.dumps(event, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256((prev_hash + canonical).encode("utf-8")).hexdigest()


def read_events(path: Path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            events.append(json.loads(line))
    return events


def verify_chain(path: Path) -> bool:
    prev = ""
    for record in read_events(path):
        event = {k: v for k, v in record.items() if k not in ("hash", "prev_hash")}
        if record.get("prev_hash") != prev:
            return False
        if record.get("hash") != _line_hash(prev, event):
            return False
        prev = record["hash"]
    return True


def _append(path: Path, event: dict) -> dict:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    events = read_events(path)
    prev = events[-1]["hash"] if events else ""
    record = {**event, "prev_hash": prev}
    record["hash"] = _line_hash(prev, event)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def record_predictions(path: Path, *, source_id: str, matches: list[dict]) -> list[dict]:
    """Append one frozen prediction event per match (schema v2).

    Each event freezes every source's 1X2 probabilities (market de-vig,
    model_dc, model_elo, blended) plus model version, params/input
    hashes, data cutoff and degradation level, so calibration can be
    audited per source later. v1 events remain readable.
    """
    recorded = []
    for match in matches:
        market = (match.get("probabilities") or {}).get("markets", {}).get("1x2")
        model = match.get("model") or {}
        if not market and not model:
            continue
        market_probabilities = (
            {
                label: outcome["probability"]
                for label, outcome in market["outcomes"].items()
            }
            if market
            else None
        )
        sources: dict[str, dict] = {}
        if market_probabilities:
            sources["market_devig"] = {
                "probabilities": market_probabilities,
                "method": market.get("method", ""),
            }
        for source_name in ("model_dc", "model_elo"):
            source_pred = (model.get("sources") or {}).get(source_name)
            if source_pred:
                sources[source_name] = {
                    "probabilities": source_pred["probabilities_1x2"],
                    "model_version": source_pred.get("model_version", ""),
                    "params_hash": source_pred.get("params_hash", ""),
                    "input_hash": source_pred.get("input_hash", ""),
                    "data_cutoff": source_pred.get("data_cutoff", ""),
                    "train_matches": source_pred.get("train_matches", 0),
                    "lambda_home": source_pred.get("lambda_home"),
                    "lambda_away": source_pred.get("lambda_away"),
                    "degradation_level": source_pred.get("degradation_level", ""),
                }
        blended = (model.get("blended") or {}).get("probabilities_1x2")
        if blended:
            sources["blended"] = {
                "probabilities": blended,
                "weights": (model.get("blended") or {}).get("weights", {}),
            }
        headline = blended or market_probabilities or {}
        if not headline:
            continue
        dc_source = sources.get("model_dc", {})
        event = {
            "type": "prediction",
            "schema_version": LEDGER_SCHEMA_VERSION,
            "prediction_id": "pred-" + secrets.token_hex(6),
            "source_id": source_id,
            "match_num": str(match.get("num", "")),
            "home": match.get("home", ""),
            "away": match.get("away", ""),
            "league": match.get("league", ""),
            "kickoff_at": match.get("kickoff_at", ""),
            "market": "1x2",
            "probabilities": headline,
            "sources": sources,
            "model_version": dc_source.get("model_version", ""),
            "params_hash": dc_source.get("params_hash", ""),
            "input_hash": dc_source.get("input_hash", ""),
            "data_cutoff": dc_source.get("data_cutoff", ""),
            "train_matches": dc_source.get("train_matches", 0),
            "degradation_level": model.get("degradation_level", "L3" if not model else ""),
            "method": "blended" if blended else (market.get("method", "") if market else ""),
            "recorded_at": _now_iso(),
        }
        recorded.append(_append(path, event))
    return recorded


def record_result(
    path: Path, *, prediction_id: str, outcome: str, score: str = ""
) -> dict:
    events = read_events(path)
    prediction = next(
        (e for e in events if e.get("type") == "prediction" and e.get("prediction_id") == prediction_id),
        None,
    )
    if prediction is None:
        raise ValueError("prediction_id not found in ledger")
    if outcome not in prediction["probabilities"]:
        raise ValueError(
            f"outcome must be one of {sorted(prediction['probabilities'])}"
        )
    if any(
        e.get("type") == "result" and e.get("prediction_id") == prediction_id
        for e in events
    ):
        raise ValueError("result already recorded for this prediction (ledger is append-only)")
    return _append(
        path,
        {
            "type": "result",
            "schema_version": LEDGER_SCHEMA_VERSION,
            "prediction_id": prediction_id,
            "outcome": outcome,
            "score": score,
            "recorded_at": _now_iso(),
        },
    )


def list_predictions(path: Path) -> list[dict]:
    """Predictions with settlement state, newest first, for the ledger UI."""
    events = read_events(path)
    outcomes = {
        e["prediction_id"]: e.get("outcome")
        for e in events
        if e.get("type") == "result"
    }
    items = []
    for event in events:
        if event.get("type") != "prediction":
            continue
        outcome = outcomes.get(event["prediction_id"])
        items.append(
            {
                "prediction_id": event["prediction_id"],
                "source_id": event.get("source_id", ""),
                "match_num": event.get("match_num", ""),
                "home": event.get("home", ""),
                "away": event.get("away", ""),
                "probabilities": event.get("probabilities", {}),
                "sources": {
                    name: src.get("probabilities", {})
                    for name, src in (event.get("sources") or {}).items()
                },
                "degradation_level": event.get("degradation_level", ""),
                "method": event.get("method", ""),
                "recorded_at": event.get("recorded_at", ""),
                "outcome": outcome,
                "settled": outcome is not None,
            }
        )
    items.sort(key=lambda item: item["recorded_at"], reverse=True)
    return items



OUTCOME_ORDER = ("胜", "平", "负")


def probability_metrics(settled: list[tuple[dict, str]]) -> dict:
    """Brier / log-loss / RPS / ECE / bins for (probabilities, outcome) pairs."""
    n = len(settled)
    if n == 0:
        return {
            "settled": 0,
            "brier": None,
            "log_loss": None,
            "rps": None,
            "ece": None,
            "argmax_accuracy": None,
            "bins": [],
        }
    brier_total = log_loss_total = rps_total = 0.0
    argmax_hits = 0
    bins: dict[int, list[tuple[float, int]]] = {}
    for probabilities, outcome in settled:
        for label, p in probabilities.items():
            y = 1 if label == outcome else 0
            brier_total += (p - y) ** 2
            bins.setdefault(min(int(p * 10), 9), []).append((p, y))
        log_loss_total += -math.log(max(probabilities.get(outcome, 0.0), 1e-12))
        if all(label in probabilities for label in OUTCOME_ORDER) and outcome in OUTCOME_ORDER:
            cum_p = cum_y = 0.0
            rps = 0.0
            for label in OUTCOME_ORDER[:-1]:
                cum_p += probabilities[label]
                cum_y += 1.0 if label == outcome else 0.0
                rps += (cum_p - cum_y) ** 2
            rps_total += rps / (len(OUTCOME_ORDER) - 1)
        if max(probabilities, key=probabilities.get) == outcome:
            argmax_hits += 1
    bin_rows = []
    ece_total = 0.0
    total_points = sum(len(items) for items in bins.values())
    for bucket, items in sorted(bins.items()):
        mean_p = sum(p for p, _ in items) / len(items)
        observed = sum(y for _, y in items) / len(items)
        ece_total += len(items) / total_points * abs(mean_p - observed)
        bin_rows.append(
            {
                "range": f"{bucket / 10:.1f}-{(bucket + 1) / 10:.1f}",
                "count": len(items),
                "mean_probability": round(mean_p, 6),
                "observed_rate": round(observed, 6),
                "small_bin": len(items) < 30,
            }
        )
    return {
        "settled": n,
        "brier": round(brier_total / n, 6),
        "log_loss": round(log_loss_total / n, 6),
        "rps": round(rps_total / n, 6),
        "ece": round(ece_total, 6),
        "argmax_accuracy": round(argmax_hits / n, 6),
        "bins": bin_rows,
    }


def _temperature_scale(probabilities: dict, temperature: float) -> dict:
    scaled = {k: max(p, 1e-12) ** (1.0 / temperature) for k, p in probabilities.items()}
    total = sum(scaled.values())
    return {k: v / total for k, v in scaled.items()}


def calibration_gate(settled: list[tuple[dict, str]]) -> dict:
    """Gate for enabling a calibration layer (idea borrowed, thresholds ours).

    Requires n >= MIN_SAMPLE_FOR_CLAIM, fits a temperature on the first
    60% in time order, and enables only if the paired log-loss
    improvement on the last 40% exceeds max(0.001, 1.96 * SE).
    """
    n = len(settled)
    gate = {
        "eligible": False,
        "enabled": False,
        "settled": n,
        "min_sample": MIN_SAMPLE_FOR_CLAIM,
        "reason": "",
    }
    if n < MIN_SAMPLE_FOR_CLAIM:
        gate["reason"] = f"样本 {n} < {MIN_SAMPLE_FOR_CLAIM}，校准层不启用。"
        return gate
    split = int(n * 0.6)
    train, test = settled[:split], settled[split:]
    best_temp, best_ll = 1.0, None
    for temp in (0.6, 0.8, 1.0, 1.25, 1.5, 2.0):
        ll = sum(
            -math.log(max(_temperature_scale(p, temp).get(o, 0.0), 1e-12))
            for p, o in train
        )
        if best_ll is None or ll < best_ll:
            best_temp, best_ll = temp, ll
    diffs = []
    for probabilities, outcome in test:
        raw = -math.log(max(probabilities.get(outcome, 0.0), 1e-12))
        calibrated = -math.log(
            max(_temperature_scale(probabilities, best_temp).get(outcome, 0.0), 1e-12)
        )
        diffs.append(raw - calibrated)
    mean_diff = sum(diffs) / len(diffs)
    variance = sum((d - mean_diff) ** 2 for d in diffs) / max(1, len(diffs) - 1)
    standard_error = math.sqrt(variance / len(diffs))
    threshold = max(0.001, 1.96 * standard_error)
    gate.update(
        {
            "eligible": True,
            "enabled": mean_diff > threshold,
            "temperature": best_temp,
            "paired_improvement": round(mean_diff, 6),
            "threshold": round(threshold, 6),
            "test_settled": len(test),
            "reason": (
                "配对改进显著，校准层可启用。"
                if mean_diff > threshold
                else "配对改进未达显著门槛，校准层保持关闭。"
            ),
        }
    )
    return gate


def calibration_stats(path: Path) -> dict:
    events = read_events(path)
    predictions = {
        e["prediction_id"]: e for e in events if e.get("type") == "prediction"
    }
    settled: list[tuple[dict, str]] = []
    settled_by_source: dict[str, list[tuple[dict, str]]] = {}
    for event in events:
        if event.get("type") != "result":
            continue
        prediction = predictions.get(event["prediction_id"])
        if not prediction:
            continue
        settled.append((prediction["probabilities"], event["outcome"]))
        for name, source in (prediction.get("sources") or {}).items():
            probabilities = source.get("probabilities")
            if probabilities:
                settled_by_source.setdefault(name, []).append(
                    (probabilities, event["outcome"])
                )
    n = len(settled)
    stats: dict[str, Any] = {
        "predictions_recorded": len(predictions),
        "settled": n,
        "pending": len(predictions) - n,
        "chain_valid": verify_chain(path),
        "schema_version": LEDGER_SCHEMA_VERSION,
        "sample_note": (
            f"已结算样本 {n} 场。"
            + (
                f"样本少于 {MIN_SAMPLE_FOR_CLAIM} 场，不构成准确率证据，不得对外宣称。"
                if n < MIN_SAMPLE_FOR_CLAIM
                else "样本量达到最低宣称门槛，仍须附完整账本与口径。"
            )
        ),
        "by_source": {
            name: probability_metrics(pairs)
            for name, pairs in sorted(settled_by_source.items())
        },
        "calibration_gate": calibration_gate(settled),
    }
    stats.update(probability_metrics(settled))
    stats.pop("settled", None)
    stats["settled"] = n
    return stats
