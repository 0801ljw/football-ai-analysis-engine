import json
from pathlib import Path

import pytest

from app.import_service import import_odds_payload
from app.ledger import calibration_stats, record_result, verify_chain
from app.probability import de_vig_market, match_probabilities

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = {
    "matches": {
        "001": {"主队": "示例主队", "客队": "示例客队",
                "胜平负": {"胜": 2.0, "平": 3.2, "负": 3.6}}
    }
}


def test_de_vig_normalizes_and_reports_margin():
    result = de_vig_market({"胜": 2.0, "平": 3.2, "负": 3.6})
    probs = [o["probability"] for o in result["outcomes"].values()]
    assert abs(sum(probs) - 1.0) < 1e-5
    assert result["overround"] > 1.0 and result["margin"] > 0
    assert result["outcomes"]["胜"]["probability"] > result["outcomes"]["负"]["probability"]


def test_de_vig_rejects_bad_odds():
    assert de_vig_market({"胜": 1.0, "负": 2.0}) is None
    assert de_vig_market({"胜": "2.0", "负": 2.0}) is None
    assert de_vig_market({"胜": 2.0}) is None
    assert match_probabilities({"胜平负": {"胜": True, "负": 2.0}})["markets"] == {}


def test_import_writes_prediction_and_ledger(tmp_path):
    result = import_odds_payload(
        SAMPLE, source_declaration="合成样例", imports_root=tmp_path / "imports",
        ledger_path=tmp_path / "ledger.jsonl",
    )
    prediction = result["prediction"]
    assert prediction["schema_version"] == "1.2"
    assert prediction["probability_model"]["independent_model"] is False
    market = prediction["matches"][0]["probabilities"]["markets"]["1x2"]
    assert abs(sum(o["probability"] for o in market["outcomes"].values()) - 1.0) < 1e-5
    pred_file = tmp_path / "imports" / result["import_id"] / "prediction.json"
    assert json.loads(pred_file.read_text(encoding="utf-8"))["run_id"] == result["import_id"]
    assert len(result["ledger_prediction_ids"]) == 1
    assert "去水市场隐含概率" in (pred_file.parent / "report.html").read_text(encoding="utf-8")


def test_ledger_settlement_and_calibration_honesty(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    result = import_odds_payload(
        SAMPLE, source_declaration="合成样例", imports_root=tmp_path / "imports",
        ledger_path=ledger,
    )
    pid = result["ledger_prediction_ids"][0]
    stats = calibration_stats(ledger)
    assert stats["settled"] == 0 and stats["brier"] is None
    record_result(ledger, prediction_id=pid, outcome="胜")
    stats = calibration_stats(ledger)
    assert stats["settled"] == 1 and stats["argmax_accuracy"] == 1.0
    assert stats["brier"] is not None and stats["bins"]
    assert "不构成准确率证据" in stats["sample_note"]
    assert verify_chain(ledger)
    with pytest.raises(ValueError):
        record_result(ledger, prediction_id=pid, outcome="平")  # duplicate
    with pytest.raises(ValueError):
        record_result(ledger, prediction_id="pred-nope", outcome="胜")


def test_ledger_tamper_breaks_chain(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    result = import_odds_payload(
        SAMPLE, source_declaration="合成样例", imports_root=tmp_path / "imports",
        ledger_path=ledger,
    )
    record_result(ledger, prediction_id=result["ledger_prediction_ids"][0], outcome="胜")
    lines = ledger.read_text(encoding="utf-8").splitlines()
    record = json.loads(lines[0])
    record["home"] = "篡改"
    lines[0] = json.dumps(record, ensure_ascii=False)
    ledger.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert not verify_chain(ledger)


def test_signing_skeleton_and_trademark_doc():
    skeleton = json.loads(
        (ROOT / "desktop/src-tauri/tauri.updater.conf.example.json").read_text(encoding="utf-8")
    )
    assert "REPLACE_WITH" in skeleton["plugins"]["updater"]["pubkey"]
    main_conf = json.loads(
        (ROOT / "desktop/src-tauri/tauri.conf.json").read_text(encoding="utf-8")
    )
    assert "updater" not in main_conf.get("plugins", {})  # not enabled
    assert main_conf["bundle"]["createUpdaterArtifacts"] is False
    signing = (ROOT / "docs/SIGNING_AND_UPDATES.md").read_text(encoding="utf-8")
    assert "未启用" in signing and "绝不进仓库" in signing
    trademark = (ROOT / "docs/TRADEMARK_CHECK.md").read_text(encoding="utf-8")
    assert "pitchmind.live" in trademark and "不是法律意见" in trademark
