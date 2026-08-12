"""代码场景边界与对抗用例。"""

import pytest

from nlp_watermark import analyze_code, embed_code, extract_code
from nlp_watermark.code.codebook import default_code_codebook
from nlp_watermark.errors import CapacityError, ExtractionError
from tests.conftest import code_corpus


def test_no_false_positive_on_clean_code(warm_code):
    with pytest.raises(ExtractionError):
        extract_code(code_corpus(4))


def test_wrong_seed_fails(warm_code):
    r = embed_code(code_corpus(4), "secret", seed="right")
    with pytest.raises(ExtractionError):
        extract_code(r.text, seed="wrong")


def test_heavy_tamper_fails(warm_code):
    """把每个出现点都翻成另一个变体：CRC 必须拦下，不得静默解出错误载荷。"""
    cb = default_code_codebook()
    groups = {f"id:{g.id}": g for g in cb.identifier_groups}
    groups |= {f"en:{g.id}": g for g in cb.comment_en_groups}
    groups |= {f"zh:{g.id}": g for g in cb.zh.groups}

    r = embed_code(code_corpus(4), "genuine", seed="s1")
    parts, cursor = [], 0
    for s in sorted(r.sites, key=lambda s: s.span_out[0]):
        words = groups[s.group_id].words
        flipped = words[(words.index(s.chosen) + 1) % len(words)]
        parts.append(r.text[cursor:s.span_out[0]])
        parts.append(flipped)
        cursor = s.span_out[1]
    parts.append(r.text[cursor:])
    tampered = "".join(parts)

    with pytest.raises(ExtractionError):
        extract_code(tampered, seed="s1")


def test_empty_source(warm_code):
    with pytest.raises(CapacityError):
        embed_code("", "x")
    with pytest.raises(ExtractionError) as ei:
        extract_code("")
    assert ei.value.reason == "no_sites"


def test_zero_site_code(warm_code):
    report = analyze_code("x = 1\ny = x + 2\n")
    assert report.capacity_bits == 0
    assert report.sites == ()


def test_pure_comment_file(warm_code):
    src = "# init the buffer\n" * 8  # 16 bit，恰好一个空载荷帧
    r = embed_code(src, "")
    assert extract_code(r.text).payload == b""


def test_fragment_extraction_comment_tail(warm_code):
    """截取注释密集的尾部片段：en/zh 位点稳健，应足以恢复。"""
    src = code_corpus(10)
    r = embed_code(src, "frag", seed="s1")
    # 从追加注释块的起点截断，片段内只剩 en/zh 注释位点
    tail = r.text[r.text.index("# 我们"):]
    ex = extract_code(tail, seed="s1")
    assert ex.payload == b"frag"


def test_extract_tolerates_broken_tail(warm_code):
    """水印源码后拼接未终结字符串：容错词法仍能读出前缀位点。"""
    r = embed_code(code_corpus(4), "tol-3", seed="s1")
    broken = r.text + '\ns = """未终结\n'
    ex = extract_code(broken, seed="s1")
    assert ex.payload == b"tol-3"
