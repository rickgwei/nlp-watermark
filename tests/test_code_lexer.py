"""词法分类器测试：出现处 plain 判定、pragma 识别、坐标精确性。"""

import pytest

from nlp_watermark.code.lexer import lex_source
from nlp_watermark.errors import SourceParseError


def occs(src, word):
    return [o for o in lex_source(src).names if o.word == word]


def plain_flags(src, word):
    return [o.plain for o in occs(src, word)]


@pytest.mark.parametrize(
    "src,word,expected",
    [
        # 属性访问：点后非平凡，点前平凡
        ("a.idx\n", "idx", [False]),
        ("a.idx\n", "a", [True]),
        ("idx.attr\n", "idx", [True]),
        ("idx.attr\n", "attr", [False]),
        # kwarg vs 顶层赋值 vs 注解赋值 vs 下标赋值
        ("f(idx=1)\n", "idx", [False]),
        ("idx = 1\n", "idx", [True]),
        ("idx: int = 1\n", "idx", [True]),
        ("d[idx] = 1\n", "idx", [True]),
        # f-string：插值内平凡（必须跟随改名）、调试符 = 非平凡
        ('f"{idx}"\n', "idx", [True]),
        ('f"{idx=}"\n', "idx", [False]),
        ('f"{obj.idx}"\n', "idx", [False]),
        ('f"{val:>{num}}"\n', "num", [True]),
        # def/class 名与参数
        ("def idx(): pass\n", "idx", [False]),
        ("class idx: pass\n", "idx", [False]),
        ("def f(idx): pass\n", "idx", [False]),
        ("def f(idx=1): pass\n", "idx", [False]),
        # 参数括号内全部排除（含默认值表达式——故意保守）
        ("def f(x=idx): pass\n", "idx", [False]),
        ("def f(x: idx = 1): pass\n", "idx", [False]),
        # 返回注解在括号外：平凡
        ("def f() -> idx: pass\n", "idx", [True]),
        # import 行
        ("import idx\n", "idx", [False]),
        ("from idx import tmp\n", "idx", [False]),
        ("from idx import tmp\n", "tmp", [False]),
        ("import os, idx\n", "idx", [False]),
        # lambda：参数段非平凡、body 平凡
        ("g = lambda idx: idx + 1\n", "idx", [False, True]),
        ("g = lambda x=idx: x\n", "idx", [False]),
        # 绑定语句：global/del/as/walrus/装饰器都平凡（整体一致改名安全）
        ("def f():\n    global idx\n    idx = 1\n", "idx", [True, True]),
        ("del idx\n", "idx", [True]),
        ("with open('x') as idx:\n    pass\n", "idx", [True]),
        ("(idx := 3)\n", "idx", [True]),
        ("@idx\ndef f(): pass\n", "idx", [True]),
        # 分号后 import 状态复位
        ("idx = 1; import os\n", "idx", [True]),
    ],
)
def test_plain_classification(src, word, expected):
    assert plain_flags(src, word) == expected


def test_keywords_not_recorded():
    lx = lex_source("for idx in range(3):\n    pass\n")
    words = [o.word for o in lx.names]
    assert "for" not in words and "in" not in words and "pass" not in words
    assert "idx" in words


def test_multiline_call_kwarg():
    src = "f(\n    idx  # note\n    = 1,\n)\n"
    assert plain_flags(src, "idx") == [False]


@pytest.mark.parametrize(
    "src,pragma",
    [
        ("#!/usr/bin/env python3\nx = 1\n", True),
        ("# -*- coding: utf-8 -*-\nx = 1\n", True),
        ("x = 1  # type: ignore\n", True),
        ("x = 1  # noqa\n", True),
        ("x = 1  #type:ignore\n", True),
        ("x = 1  # fmt: off\n", True),
        ("x = 1  # pylint: disable=all\n", True),
        ("x = 1  # 普通注释 init buffer\n", False),
        ("x = 1  # typed note\n", False),
    ],
)
def test_pragma_detection(src, pragma):
    comments = lex_source(src).comments
    assert len(comments) == 1
    assert comments[0].is_pragma is pragma


def test_offsets_exact_crlf_and_no_trailing_newline():
    src = "val = 1  # aa 确实\r\nidx = 2\r\ntmp = 3"
    lx = lex_source(src)
    for o in lx.names:
        assert src[o.start:o.end] == o.word
    for c in lx.comments:
        assert src[c.start:c.start + len(c.text)] == c.text
        assert "\r" not in c.text


def test_offsets_exact_on_fstring_and_nesting():
    src = 'def g(a):\n    return f"v={a!r} idx={idx + a}"\n\nidx = 4\n'
    lx = lex_source(src)
    for o in lx.names:
        assert src[o.start:o.end] == o.word


def test_strict_raises_on_unterminated_string():
    with pytest.raises(SourceParseError):
        lex_source('s = """abc\n', strict=True)


def test_tolerant_keeps_prefix_tokens():
    lx = lex_source('idx = 1\ns = """abc\n', strict=False)
    assert lx.complete is False
    assert [o.word for o in lx.names][0] == "idx"


def test_empty_source():
    lx = lex_source("")
    assert lx.names == () and lx.comments == () and lx.complete
