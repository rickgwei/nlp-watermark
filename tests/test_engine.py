from itertools import product

import pytest

from nlp_watermark.codebook import FORMAT_ID, Codebook, default_codebook
from nlp_watermark.engine import resolve_block
from nlp_watermark.tokenizer import TokenSession


@pytest.fixture(scope="module")
def session():
    return TokenSession(default_codebook())


def test_single_site(session):
    res = resolve_block(session, "今天天气确实不错")
    assert len(res.sites) == 1
    site = res.sites[0]
    assert res.tokens[site.token_index] == "确实"
    assert site.group.id == "adv-01"


def test_no_sites(session):
    res = resolve_block(session, "今天天气很好")
    assert res.sites == ()


def test_guard_hit(session):
    res = resolve_block(session, "我们买了一笼包子")
    hits = [res.tokens[s.token_index] for s in res.sites]
    assert "笼" in hits


def test_guard_miss(session):
    # 「一笼鸟」：鸟不在白名单，笼 不构成位点
    res = resolve_block(session, "他养了一笼鸟")
    hits = [res.tokens[s.token_index] for s in res.sites]
    assert "笼" not in hits


def test_multi_site_enumeration(session):
    res = resolve_block(session, "他的确经常来这里")
    words = [res.tokens[s.token_index] for s in res.sites]
    assert "的确" in words and "经常" in words


def test_assignment_space_cap(session):
    # 6 个位点 → 2^6 = 64 > 16 → 整块不可用
    res = resolve_block(session, "确实好像立刻竟然连忙忽然")
    assert res.sites == ()


def test_four_sites_within_cap(session):
    # 4 个位点 → 2^4 = 16，不超上限；若稳定性通过则全部可用
    res = resolve_block(session, "他确实好像立刻走了竟然没说")
    # 不强制要求 4 个全可用（稳定性测试可能拒绝），但要么全有要么全无
    assert len(res.sites) in (0, 4)


def make_session(groups):
    data = {"format": FORMAT_ID, "name": "t", "version": "0", "groups": groups}
    return TokenSession(Codebook.from_dict(data))


def test_merge_conflict_rejects_whole_block():
    # 构造替换后并词的冲突（jieba 已 pin 0.42.1，切分行为稳定）：
    # 「立刻馆开门」→ 立刻|馆|开门，候选位点 立刻；
    # 指派 图书 → 「图书馆开门」被切成 图书馆|开门，与模板 [图书, 馆, 开门]
    # 不同构 → 整块不可用
    sess = make_session([{"id": "t1", "words": ["立刻", "图书"]}])
    res = resolve_block(sess, "立刻馆开门")
    assert res.sites == ()
    # 对称性：嵌入端不动此块，提取端看到相同字符串 → 同判
    res2 = resolve_block(sess, "立刻馆开门")
    assert res2.sites == ()
    # 变体字符串本身也不会误报位点（图书馆|开门 中无码本词）
    res3 = resolve_block(sess, "图书馆开门")
    assert res3.sites == ()


def symmetric_check(sess, block):
    """对块的每种可用指派验证：重解析得到相同位点序列（对称性核心性质）。"""
    res = resolve_block(sess, block)
    if not res.sites:
        return res
    for assignment in product(*(range(len(s.group.words)) for s in res.sites)):
        variant_tokens = list(res.tokens)
        for site, v in zip(res.sites, assignment):
            variant_tokens[site.token_index] = site.group.words[v]
        variant_text = "".join(variant_tokens)
        res2 = resolve_block(sess, variant_text)
        assert len(res2.sites) == len(res.sites), variant_text
        assert [s.token_index for s in res2.sites] == [
            s.token_index for s in res.sites
        ], variant_text
        assert [s.group.id for s in res2.sites] == [
            s.group.id for s in res.sites
        ], variant_text
    return res


@pytest.mark.parametrize(
    "block",
    [
        "今天天气确实不错",
        "我们买了一笼包子",
        "他的确经常来这里",
        "如果明天下雨我们就待在里面",
        "他买了一部手机而且很便宜",
        "虽然已经很晚了但是他依然在工作",
    ],
)
def test_symmetry_on_real_blocks(session, block):
    symmetric_check(session, block)


def test_all_or_nothing(session):
    # 任何块的判定结果：要么 sites 全部保留，要么为空——不存在部分可用
    # （由实现结构保证，这里对一批块做冒烟断言：可用块的每个指派都稳定）
    for block in ["确实好像来了", "大约十点之前到", "他特意去了外面"]:
        symmetric_check(session, block)
