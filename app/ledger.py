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

LEDGER_SCHEMA_VERSION = "1"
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
    """Append one prediction event per match that has 1x2 probabilities."""
    recorded = []
    for match in matches:
        market = (match.get("probabilities") or {}).get("markets", {}).get("1x2")
        if not market:
            continue
        probabilities = {
            label: outcome["probability"]
            for label, outcome in market["outcomes"].items()
        }
        event = {
            "type": "prediction",
            "schema_version": LEDGER_SCHEMA_VERSION,
            "prediction_id": "pred-" + secrets.token_hex(6),
            "source_id": source_id,
            "match_num": str(match.get("num", "")),
            "home": match.get("home", ""),
            "away": match.get("away", ""),
            "market": "1x2",
            "probabilities": probabilities,
            "method": market.get("method", ""),
            "recorded_at": _now_iso(),
        }
        recorded.append(_append(path, event))
    return recorded


def record_result(path: Path, *, prediction_id: str, outcome: str) -> dict:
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
                "method": event.get("method", ""),
                "recorded_at": event.get("recorded_at", ""),
                "outcome": outcome,
                "settled": outcome is not None,
            }
        )
    items.sort(key=lambda item: item["recorded_at"], reverse=True)
    return items


def calibration_stats(path: Path) -> dict:
    events = read_events(path)
    predictions = {
        e["prediction_id"]: e for e in events if e.get("type") == "prediction"
    }
    settled = []
    for event in events:
        if event.get("type") != "result":
            continue
        prediction = predictions.get(event["prediction_id"])
        if prediction:
            settled.append((prediction["probabilities"], event["outcome"]))

    n = len(settled)
    stats: dict[str, Any] = {
        "predictions_recorded": len(predictions),
        "settled": n,
        "pending": len(predictions) - n,
        "chain_valid": verify_chain(path),
        "sample_note": (
            f"已结算样本 {n} 场。"
            + (
                f"样本少于 {MIN_SAMPLE_FOR_CLAIM} 场，不构成准确率证据，不得对外宣称。"
                if n < MIN_SAMPLE_FOR_CLAIM
                else "样本量达到最低宣称门槛，仍须附完整账本与口径。"
            )
        ),
    }
    if n == 0:
        stats.update({"brier": None, "log_loss": None, "argmax_accuracy": None, "bins": []})
        return stats

    brier_total = 0.0
    log_loss_total = 0.0
    argmax_hits = 0
    bins: dict[int, list[tuple[float, int]]] = {}
    for probabilities, outcome in settled:
        for label, p in probabilities.items():
            y = 1 if label == outcome else 0
            brier_total += (p - y) ** 2
            bucket = min(int(p * 10), 9)
            bins.setdefault(bucket, []).append((p, y))
        p_outcome = max(probabilities.get(outcome, 0.0), 1e-12)
        log_loss_total += -math.log(p_outcome)
        if max(probabilities, key=probabilities.get) == outcome:
            argmax_hits += 1

    stats.update(
        {
            "brier": round(brier_total / n, 6),
            "log_loss": round(log_loss_total / n, 6),
            "argmax_accuracy": round(argmax_hits / n, 6),
            "bins": [
                {
                    "range": f"{bucket / 10:.1f}-{(bucket + 1) / 10:.1f}",
                    "count": len(items),
                    "mean_probability": round(sum(p for p, _ in items) / len(items), 6),
                    "observed_rate": round(sum(y for _, y in items) / len(items), 6),
                }
                for bucket, items in sorted(bins.items())
            ],
        }
    )
    return stats
