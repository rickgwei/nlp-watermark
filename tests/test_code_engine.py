"""代码位点枚举测试：指派不变量（对称性核心）与各守卫用例。"""

import random

from nlp_watermark.code.codebook import CodeCodebook, FORMAT_ID_CODE
from nlp_watermark.code.engine import enumerate_code_sites
from nlp_watermark.codebook import FORMAT_ID, Codebook
from tests.conftest import code_corpus


def sig(sites):
    return [(s.kind, s.group.id, len(s.spans)) for s in sites]


def rebuild(source, sites, assignment):
    """按指派 {site_index: variant_index} 重拼源码（多 span 位点整体替换）。"""
    edits = []
    for i, s in enumerate(sites):
        v = assignment.get(i)
        if v is None:
            continue
        word = s.group.words[v]
        for start, end in s.spans:
            edits.append((start, end, word))
    edits.sort()
    parts, cursor = [], 0
    for start, end, word in edits:
        assert start >= cursor
        parts.append(source[cursor:start])
        parts.append(word)
        cursor = end
    parts.append(source[cursor:])
    return "".join(parts)


def code_symmetric_check(source, cb):
    """对称性核心性质：任何变体指派下重新枚举得到相同位点序列。"""
    sites = enumerate_code_sites(source, cb)
    base = sig(sites)
    # 单点翻转：逐位点试每个变体
    for i, s in enumerate(sites):
        for v in range(len(s.group.words)):
            variant = rebuild(source, sites, {i: v})
            sites2 = enumerate_code_sites(variant, cb)
            assert sig(sites2) == base, (i, v)
            for j, (t1, t2) in enumerate(zip(sites, sites2)):
                if j == i:
                    assert t2.canonical_index == v
                else:
                    assert t2.canonical_index == t1.canonical_index
    # 随机全量指派
    rng = random.Random(20260813)
    for _ in range(5):
        assignment = {
            i: rng.randrange(len(s.group.words)) for i, s in enumerate(sites)
        }
        variant = rebuild(source, sites, assignment)
        sites2 = enumerate_code_sites(variant, cb)
        assert sig(sites2) == base
        for i, t in enumerate(sites2):
            assert t.canonical_index == assignment[i]
    return sites


def test_symmetry_on_corpus(warm_code):
    sites = code_symmetric_check(code_corpus(1), warm_code)
    kinds = {s.kind for s in sites}
    assert kinds == {"id", "en", "zh"}  # 三种载体都要有覆盖


def test_identifier_site_covers_all_occurrences(warm_code):
    src = code_corpus()
    sites = enumerate_code_sites(src, warm_code)
    buf = next(s for s in sites if s.kind == "id" and s.word == "buf")
    assert len(buf.spans) == 3  # 赋值、下标写、return
    for start, end in buf.spans:
        assert src[start:end] == "buf"
    assert buf.anchor == buf.spans[0][0]


def test_sites_sorted_and_disjoint(warm_code):
    sites = enumerate_code_sites(code_corpus(2), warm_code)
    anchors = [s.anchor for s in sites]
    assert anchors == sorted(anchors)
    all_spans = sorted(sp for s in sites for sp in s.spans)
    for (a1, b1), (a2, b2) in zip(all_spans, all_spans[1:]):
        assert b1 <= a2


# ---- 标识符守卫用例 ----

def test_both_variants_present_disables_group(warm_code):
    src = "idx = 1\nindex = 2\nprint(idx, index)\n"
    assert enumerate_code_sites(src, warm_code) == []


def test_other_variant_nonplain_still_disables(warm_code):
    # idx 平凡出现，但 index 以 kwarg 出现 —— 独占存在被破坏，整组弃用
    src = "idx = 1\nsorted([2, 1], key=None, index=None)\n"
    # kwarg index 语法上合法与否不影响词法枚举
    sites = enumerate_code_sites(src, warm_code)
    assert [s.word for s in sites if s.kind == "id"] == []


def test_mixed_plain_nonplain_disables(warm_code):
    src = "def f(idx):\n    return idx\n"
    assert enumerate_code_sites(src, warm_code) == []


def test_attribute_only_disables(warm_code):
    src = "obj = get()\nobj.idx\n"
    assert [s for s in enumerate_code_sites(src, warm_code) if s.kind == "id"] == []


def test_plain_identifier_is_site(warm_code):
    src = "idx = 1\nidx += 2\nprint(idx)\n"
    sites = enumerate_code_sites(src, warm_code)
    assert sig(sites) == [("id", "idx", 3)]
    code_symmetric_check(src, warm_code)


# ---- 注释守卫用例 ----

def test_en_two_sites_same_group(warm_code):
    src = "# init and initialize\n"
    sites = enumerate_code_sites(src, warm_code)
    assert sig(sites) == [("en", "init", 1), ("en", "init", 1)]
    assert [s.canonical_index for s in sites] == [0, 1]
    code_symmetric_check(src, warm_code)


def test_en_maximal_run_no_partial_match(warm_code):
    # temperature 不是 temp 的位点（最大化串整体等值才算）
    src = "# temperature rises\n"
    assert enumerate_code_sites(src, warm_code) == []


def test_en_case_sensitive(warm_code):
    src = "# Init the module\n"
    assert enumerate_code_sites(src, warm_code) == []


def test_pragma_comment_has_no_sites(warm_code):
    assert enumerate_code_sites("x = 1  # type: ignore\n", warm_code) == []
    assert enumerate_code_sites("#!/usr/bin/env python3\n", warm_code) == []


def test_identifier_word_in_comment_does_not_conflict(warm_code):
    # 注释里的 buffer 是 en 位点，不影响代码里 buf 的 id 位点判定
    src = "buf = alloc()\n# flush the buffer\n"
    sites = enumerate_code_sites(src, warm_code)
    assert sig(sites) == [("id", "buf", 1), ("en", "buf", 1)]
    code_symmetric_check(src, warm_code)


def test_zh_comment_sites(warm_code):
    src = "# 今天天气确实不错\n"
    sites = enumerate_code_sites(src, warm_code)
    assert sig(sites) == [("zh", "adv-01", 1)]
    code_symmetric_check(src, warm_code)


def test_zh_merge_conflict_rejected_in_comment():
    # 复用文本场景的并词冲突构造：立刻|馆 指派为 图书 后切分改变 → 整块弃用
    zh = Codebook.from_dict(
        {"format": FORMAT_ID, "name": "t", "version": "0",
         "groups": [{"id": "t1", "words": ["立刻", "图书"]}]}
    )
    cb = CodeCodebook.from_dict(
        {"format": FORMAT_ID_CODE, "name": "t", "version": "0",
         "identifier_groups": [], "comment_en_groups": []},
        zh=zh,
    )
    assert enumerate_code_sites("# 立刻馆开门\n", cb) == []


def test_docstring_not_a_carrier(warm_code):
    src = '"""模块说明：init the buffer 确实如此。"""\nx = 1\n'
    assert enumerate_code_sites(src, warm_code) == []
