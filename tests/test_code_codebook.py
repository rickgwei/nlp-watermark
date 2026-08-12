"""代码码本校验测试。"""

import json

import pytest

from nlp_watermark.code.codebook import (
    FORMAT_ID_CODE,
    CodeCodebook,
    default_code_codebook,
)
from nlp_watermark.errors import CodebookError


def make(identifier_groups=(), comment_en_groups=()):
    return {
        "format": FORMAT_ID_CODE,
        "name": "t",
        "version": "0",
        "identifier_groups": list(identifier_groups),
        "comment_en_groups": list(comment_en_groups),
    }


def test_default_loads(warm_code):
    cb = warm_code
    assert cb.name == "core-code"
    assert len(cb.identifier_groups) == 30
    assert len(cb.comment_en_groups) == 30
    assert cb.zh.name == "core-zh"
    assert cb.id_word_to_group["index"][1] == 1  # 规范索引 = 列表下标
    assert cb.en_word_to_group["initialize"][1] == 1


def test_default_cached():
    assert default_code_codebook() is default_code_codebook()


def test_sha256_stable(warm_code):
    from importlib import resources

    raw = resources.files("nlp_watermark").joinpath("data/codebook_code.json").read_bytes()
    again = CodeCodebook.from_dict(json.loads(raw), raw_bytes=raw)
    assert again.sha256 == warm_code.sha256


def test_wrong_format_id():
    with pytest.raises(CodebookError):
        CodeCodebook.from_dict({"format": "nlp-watermark-codebook/1", "groups": []})


@pytest.mark.parametrize(
    "groups,fragment",
    [
        ([{"id": "g", "words": ["class", "tmpx"]}], "关键字"),
        ([{"id": "g", "words": ["match", "matches"]}], "关键字"),
        ([{"id": "g", "words": ["print", "show"]}], "关键字"),
        ([{"id": "g", "words": ["rb", "raw"]}], "字符串前缀"),
        ([{"id": "g", "words": ["Idx", "index2"]}], "小写标识符"),
        ([{"id": "g", "words": ["a", "bb"]}], "小写标识符"),
        ([{"id": "g", "words": ["aa", "bb", "cc"]}], "2 的幂"),
        ([{"id": "g", "words": ["aa", "aa"]}], "重复"),
        (
            [{"id": "g1", "words": ["aa", "bb"]},
             {"id": "g2", "words": ["bb", "cc"]}],
            "同时属于",
        ),
        (
            [{"id": "g1", "words": ["aa", "bb"]},
             {"id": "g1", "words": ["cc", "dd"]}],
            "id 重复",
        ),
    ],
)
def test_identifier_violations(groups, fragment):
    with pytest.raises(CodebookError) as ei:
        CodeCodebook.from_dict(make(identifier_groups=groups))
    assert fragment in str(ei.value)


@pytest.mark.parametrize(
    "groups,fragment",
    [
        ([{"id": "g", "words": ["noqa", "skip"]}], "pragma"),
        ([{"id": "g", "words": ["type", "kind"]}], "pragma"),
        ([{"id": "g", "words": ["Init", "initialize"]}], "小写字母"),
        ([{"id": "g", "words": ["in_it", "initialize"]}], "小写字母"),
    ],
)
def test_en_violations(groups, fragment):
    with pytest.raises(CodebookError) as ei:
        CodeCodebook.from_dict(make(comment_en_groups=groups))
    assert fragment in str(ei.value)


def test_violations_all_collected():
    groups = [{"id": "g", "words": ["class", "aa", "bb"]}]
    with pytest.raises(CodebookError) as ei:
        CodeCodebook.from_dict(make(identifier_groups=groups))
    assert len(ei.value.violations) >= 2  # 关键字 + 非 2 的幂


def test_cross_section_overlap_allowed():
    cb = CodeCodebook.from_dict(
        make(
            identifier_groups=[{"id": "buf", "words": ["buf", "buffer"]}],
            comment_en_groups=[{"id": "buf", "words": ["buf", "buffer"]}],
        )
    )
    assert cb.id_word_to_group["buf"][0].id == "buf"
    assert cb.en_word_to_group["buf"][0].id == "buf"
