import pytest

from nlp_watermark.codebook import FORMAT_ID, Codebook, default_codebook
from nlp_watermark.errors import CodebookError


def make(groups):
    return {"format": FORMAT_ID, "name": "t", "version": "0", "groups": groups}


def test_default_codebook_loads():
    cb = default_codebook()
    assert cb.name == "core-zh"
    assert len(cb.groups) == 50
    assert len(cb.sha256) == 64
    group, idx = cb.lookup("的确")
    assert group.id == "adv-01" and idx == 1
    assert cb.lookup("不存在词") is None
    # guard 组
    clf, _ = cb.lookup("屉")
    assert clf.guard_next and "包子" in clf.guard_next


def test_default_codebook_cached():
    assert default_codebook() is default_codebook()


def test_bad_format_field():
    with pytest.raises(CodebookError):
        Codebook.from_dict({"format": "nope", "groups": []})


def test_rule1_word_in_two_groups():
    data = make([
        {"id": "a", "words": ["确实", "的确"]},
        {"id": "b", "words": ["确实", "果真"]},
    ])
    with pytest.raises(CodebookError, match="同时属于"):
        Codebook.from_dict(data)


def test_rule2_non_han_word():
    data = make([{"id": "a", "words": ["确实", "de确"]}])
    with pytest.raises(CodebookError, match="非汉字"):
        Codebook.from_dict(data)


def test_rule3_guard_overlaps_group_word():
    data = make([
        {"id": "a", "words": ["包子", "馒头"]},
        {"id": "clf", "words": ["笼", "屉"],
         "guard": {"type": "next_word_in", "list": ["包子"]}},
    ])
    with pytest.raises(CodebookError, match="零交集"):
        Codebook.from_dict(data)


def test_rule4_group_size_not_power_of_two():
    data = make([{"id": "a", "words": ["确实", "的确", "果真"]}])
    with pytest.raises(CodebookError, match="2 的幂"):
        Codebook.from_dict(data)


def test_rule4_single_word_group():
    data = make([{"id": "a", "words": ["确实"]}])
    with pytest.raises(CodebookError):
        Codebook.from_dict(data)


def test_rule4_duplicate_in_group():
    data = make([{"id": "a", "words": ["确实", "确实"]}])
    with pytest.raises(CodebookError, match="重复"):
        Codebook.from_dict(data)


def test_rule5_single_char_without_guard():
    data = make([{"id": "a", "words": ["笼", "屉"]}])
    with pytest.raises(CodebookError, match="guard"):
        Codebook.from_dict(data)


def test_violations_collected():
    data = make([
        {"id": "a", "words": ["确实", "确实", "x1", "的确"]},
        {"id": "a", "words": ["笼", "屉"]},
    ])
    try:
        Codebook.from_dict(data)
        raise AssertionError("应抛 CodebookError")
    except CodebookError as e:
        assert len(e.violations) >= 3  # 重复词、非汉字、重复 id、单字无 guard


def test_four_word_group_bits():
    data = make([{"id": "a", "words": ["确实", "的确", "果然", "果真"]}])
    cb = Codebook.from_dict(data)
    group, idx = cb.lookup("果然")
    assert group.bits_per_site == 2 and idx == 2


def test_userdict_words_include_guards():
    cb = default_codebook()
    words = cb.userdict_words
    assert "小笼包" in words and "确实" in words and "手机" in words
