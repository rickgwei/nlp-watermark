"""碎片提取专项测试。"""

import pytest

import nlp_watermark
from nlp_watermark.errors import ExtractionError
from tests.conftest import BASE_CORPUS, corpus


def cut_at_sentence(text: str, lo: int, hi: int) -> str:
    """在句号边界附近截取 [lo, hi) 片段（避免边缘子句位点受损）。"""
    start = text.find("。", lo)
    end = text.rfind("。", 0, hi)
    assert 0 <= start < end
    return text[start + 1 : end + 1]


@pytest.fixture(scope="module")
def marked():
    # 3 份语料 ≈ 114 位点；载荷 "42" 帧长 32 → 3.5+ 副本
    return nlp_watermark.embed(corpus(3), "42", seed="frag-seed")


def test_fragment_middle(marked):
    frag = cut_at_sentence(marked.text, len(marked.text) // 4, len(marked.text) * 3 // 4)
    e = nlp_watermark.extract(frag, seed="frag-seed")
    assert e.payload_text == "42"
    assert e.copies < marked.copies_embedded  # 副本数如实下降
    assert e.coverage == 1.0
    assert e.agreement == 1.0


def test_fragment_from_start(marked):
    frag = marked.text[: len(marked.text) // 2]  # 从头截取，起点相位 0
    e = nlp_watermark.extract(frag, seed="frag-seed")
    assert e.payload_text == "42"


def test_fragment_no_contiguous_copy(marked):
    # 构造起点在帧中间、bit 数恰好略多于一个帧长的片段：
    # 没有单个从相位 0 开始的连续完整副本，只能靠模 L 折叠重建
    L = marked.frame_bits
    sites = marked.sites
    start_site = L // 2  # 起点相位 = L/2 ≠ 0
    span = sites[start_site].span_out[0], sites[start_site + L + 2].span_out[1]
    frag = cut_at_sentence(marked.text, span[0] - 20, span[1] + 40)
    e = nlp_watermark.extract(frag, seed="frag-seed")
    assert e.payload_text == "42"
    assert 1.0 <= e.copies < 2.0  # 不足两个副本


def test_fragment_too_short(marked):
    # 只有几个位点的短片段：无法恢复，且如实报告 bit 数
    frag = cut_at_sentence(marked.text, 0, len(BASE_CORPUS) // 3)
    with pytest.raises(ExtractionError) as ei:
        nlp_watermark.extract(frag, seed="frag-seed")
    assert ei.value.reason in ("insufficient_bits", "crc_mismatch")
    assert 0 < ei.value.bits_found < marked.frame_bits


def test_tiny_text_insufficient(warm_session):
    with pytest.raises(ExtractionError) as ei:
        nlp_watermark.extract("今天天气确实不错。", seed="frag-seed")
    assert ei.value.reason == "insufficient_bits"
    assert ei.value.bits_found < 16


def test_no_sites(warm_session):
    with pytest.raises(ExtractionError) as ei:
        nlp_watermark.extract("hello world 123!")
    assert ei.value.reason == "no_sites"


def test_wrong_seed_fails(marked):
    with pytest.raises(ExtractionError) as ei:
        nlp_watermark.extract(marked.text, seed="not-the-seed")
    assert ei.value.reason == "crc_mismatch"


def test_tamper_majority_vote(marked):
    # 篡改一个位点（换成同组另一变体）：多数投票仍还原，agreement 如实 < 1
    site = marked.sites[5]
    lo, hi = site.span_out
    group = dict((g.id, g) for g in nlp_watermark.default_codebook().groups)[site.group_id]
    other = next(w for w in group.words if w != site.chosen)
    tampered = marked.text[:lo] + other + marked.text[hi:]
    e = nlp_watermark.extract(tampered, seed="frag-seed")
    assert e.payload_text == "42"
    assert e.agreement < 1.0
    assert e.confidence in ("高", "中")


def test_no_false_positive_on_clean_text(warm_session):
    # 固定语料（已知不误报）：无水印文本必须提取失败
    with pytest.raises(ExtractionError):
        nlp_watermark.extract(corpus(3), seed="frag-seed")
    with pytest.raises(ExtractionError):
        nlp_watermark.extract(corpus(3))


def test_confidence_scales_with_copies(warm_session):
    # 多副本 → fp 估计指数下降 → 高置信；恰好一个副本 → 置信较低
    text = corpus(3)
    r = nlp_watermark.embed(text, "A", seed="conf")  # L=24, ~4.7 副本
    e = nlp_watermark.extract(r.text, seed="conf")
    assert e.confidence == "高"
    assert e.fp_estimate < 1e-6
