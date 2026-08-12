import importlib

import pytest

import nlp_watermark

# nlp-watermark/__init__.py 中 `from .embed import embed` 把包属性 embed 重绑定为
# 函数，这里显式取模块对象
embed_mod = importlib.import_module("nlp_watermark.embed")
from nlp_watermark.errors import (
    CapacityError,
    ExtractionError,
    PayloadTooLargeError,
    SelfCheckError,
)
from tests.conftest import corpus


def test_capacity_error_numbers(warm_session):
    text = "今天天气确实不错。"  # 1 个位点
    with pytest.raises(CapacityError) as ei:
        nlp_watermark.embed(text, "42")
    assert ei.value.needed_bits == 32
    assert ei.value.available_bits == 1


def test_capacity_error_empty_text():
    with pytest.raises(CapacityError) as ei:
        nlp_watermark.embed("", "")
    assert ei.value.available_bits == 0
    with pytest.raises(ExtractionError):
        nlp_watermark.extract("")


def test_payload_too_large(warm_session):
    with pytest.raises(PayloadTooLargeError):
        nlp_watermark.embed(corpus(1), "x" * 256)


def test_invalid_utf8_bytes_payload(warm_session):
    with pytest.raises(ValueError):
        nlp_watermark.embed(corpus(1), b"\xff\xfe")


def test_pure_ascii_text(warm_session):
    report = nlp_watermark.analyze("hello world!")
    assert report.capacity_bits == 0
    assert report.max_payload_bytes < 0


def test_analyze_report(warm_session):
    report = nlp_watermark.analyze(corpus(1))
    assert report.capacity_bits == len(report.sites) > 30
    assert report.max_payload_bytes == report.capacity_bits // 8 - 2
    for s in report.sites:
        assert s.bits is None and s.original == s.chosen


def test_heavy_tamper_crc_mismatch(warm_session):
    # 重度篡改：把水印文本的所有位点词都换成组内另一变体 → 提取失败
    r = nlp_watermark.embed(corpus(1), "A", seed="t")
    groups = {g.id: g for g in nlp_watermark.default_codebook().groups}
    text = r.text
    for s in sorted(r.sites, key=lambda s: -s.span_out[0]):
        other = next(w for w in groups[s.group_id].words if w != s.chosen)
        text = text[: s.span_out[0]] + other + text[s.span_out[1]:]
    with pytest.raises(ExtractionError):
        nlp_watermark.extract(text, seed="t")


def test_self_check_error(monkeypatch, warm_session):
    # 人为制造提取结果漂移，验证自校验兜底
    real_extract = embed_mod.extract

    def bad_extract(text, **kw):
        result = real_extract(text, **kw)
        return type(result)(
            payload=b"WRONG",
            payload_text="WRONG",
            sites_read=result.sites_read,
            frame_bits=result.frame_bits,
            copies=result.copies,
            coverage=result.coverage,
            agreement=result.agreement,
            fp_estimate=result.fp_estimate,
            confidence=result.confidence,
        )

    monkeypatch.setattr(embed_mod, "extract", bad_extract)
    with pytest.raises(SelfCheckError):
        nlp_watermark.embed(corpus(1), "A")


def test_non_han_content_untouched(warm_session):
    text = "Model-X 上市了，Email: a@b.com 📱 详情如下。" + corpus(1)
    r = nlp_watermark.embed(text, "", seed="s")
    # 非汉字内容逐字符不变
    assert "Model-X" in r.text and "a@b.com" in r.text and "📱" in r.text
    assert nlp_watermark.extract(r.text, seed="s").payload_text == ""
