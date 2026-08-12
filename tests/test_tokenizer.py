import pytest

from nlp_watermark.codebook import default_codebook
from nlp_watermark.tokenizer import Segment, TokenSession, split_blocks


@pytest.fixture(scope="module")
def session():
    return TokenSession(default_codebook())


def test_split_blocks_passthrough():
    text = "今天，天气 OK👍！确实不错123。"
    segs = split_blocks(text)
    # 无损拼接
    assert "".join(s.text for s in segs) == text
    # 偏移正确
    for s in segs:
        assert text[s.start:s.start + len(s.text)] == s.text
    # 汉字块与透传段判定
    han = [s.text for s in segs if s.is_han]
    other = [s.text for s in segs if not s.is_han]
    assert han == ["今天", "天气", "确实不错", "。"] or "确实不错" in han
    assert any("👍" in t for t in other)
    assert any("123" in t for t in other)
    assert any("，" in t for t in other)


def test_split_blocks_empty_and_ascii():
    assert split_blocks("") == []
    segs = split_blocks("hello world 123!")
    assert len(segs) == 1 and not segs[0].is_han


def test_split_blocks_all_han():
    segs = split_blocks("确实不错")
    assert segs == [Segment("确实不错", True, 0)]


def test_cut_deterministic(session):
    block = "今天天气确实不错我们买了一笼包子"
    assert session.cut(block) == session.cut(block)
    # 两个独立会话结果一致
    other = TokenSession(default_codebook())
    assert session.cut(block) == other.cut(block)


def test_codebook_words_single_token(session):
    cb = default_codebook()
    for group in cb.groups:
        for w in group.words:
            if len(w) == 1:
                continue  # 单字词在孤立上下文必然单 token
            toks = session.cut(w)
            assert toks == (w,), f"码本词 {w!r} 被切成 {toks}"


def test_guard_words_single_token(session):
    for w in ("小笼包", "灌汤包", "手机", "包子"):
        assert session.cut(w) == (w,)


def test_cut_example_sentence(session):
    toks = session.cut("我们买了一笼包子")
    assert "笼" in toks and "包子" in toks
    # 笼 的下一个 token 是 包子（guard 判定依据）
    assert toks[toks.index("笼") + 1] == "包子"
