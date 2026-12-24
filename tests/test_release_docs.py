"""Release-readiness docs and brand assets stay honest and present."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _read(rel: str) -> str:
    path = ROOT / rel
    assert path.is_file(), f"missing {rel}"
    return path.read_text(encoding="utf-8")


def test_evidence_pack_covers_method_and_hold():
    text = _read("docs/EVIDENCE.md")
    for needle in ("Dixon-Coles", "walk-forward", "哈希链", "HOLD", "非投注"):
        assert needle in text


def test_release_readiness_does_not_fake_completion():
    text = _read("docs/RELEASE_READINESS.md")
    assert "未就绪" in text
    for needle in ("签名", "数据授权", "workflows", "HOLD"):
        assert needle in text


def test_challenger_doc_records_result_and_license():
    text = _read("docs/CHALLENGER.md")
    assert "penaltyblog==1.14.0" in text
    assert "MIT" in text
    assert "不进运行时" in text


def test_trademark_doc_keeps_official_search_unfinished():
    text = _read("docs/TRADEMARK_CHECK.md")
    assert "官方注册库直查未完成" in text
    assert "不是法律意见" in text


def test_brand_pngs_exist_and_are_png():
    for name in ("pitchmind-hero.png", "pitchmind-social-preview.png",
                 "pitchmind-product-tour.png"):
        data = (ROOT / "docs" / "assets" / name).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n", name
        assert len(data) > 10_000, name
