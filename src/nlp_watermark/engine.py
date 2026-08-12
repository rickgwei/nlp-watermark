"""子句级位点探测 + 全指派稳定性测试（嵌入/提取共用的核心）。

对称性不是靠「两边写得一样」，而是靠「两边调同一个函数」：
embed 与 extract 都对每个汉字块调用 resolve_block，其判定结果与块内
当前持有哪个变体无关（论证见下），因此两侧必然得到相同的位点序列。

resolve_block 规则：
1. 分词（HMM=False，确定性）；
2. 候选位点 = 属于码本的 token（带 guard 的组还需后继 token 在白名单中）；
3. 指派空间 ∏|G_i| > MAX_ASSIGNMENTS → 整块不可用（防组合爆炸）；
4. 枚举全部变体指派，逐一重构文本、重新分词，要求结果恰为
   「模板中候选位置替换为所指派变体」——任一指派失败 → 整块不可用；
5. 不可用块全有或全无：嵌入端一个字都不动，提取端因字符串未变而
   得到相同判定。

指派不变性要点：
- 非候选 token 在任何指派下字面不变 ⇒ 其码本成员资格不变；
- guard 只读后继 token，且 guard 白名单与全部组词零交集（码本校验
  规则 3）⇒ guard 判定在任何指派下结果相同；
- 指派族由「模板 + 各组变体集合」生成，从族中任意成员出发重建的
  族是同一个集合 ⇒ 判定结果与当前文本无关。
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product

from .codebook import Group
from .tokenizer import TokenSession, split_blocks

MAX_ASSIGNMENTS = 16


@dataclass(frozen=True)
class BlockSite:
    """块内的一个载体位点。token_index 为块 token 序列中的下标。"""

    token_index: int
    group: Group


@dataclass(frozen=True)
class BlockResolution:
    """一个汉字块的判定结果。sites 为空表示无位点或整块不可用。"""

    tokens: tuple[str, ...]
    sites: tuple[BlockSite, ...]


def resolve_block(session: TokenSession, block: str) -> BlockResolution:
    """判定一个纯汉字块的可用载体位点（嵌入/提取两侧共用）。"""
    tokens = session.cut(block)
    codebook = session.codebook

    candidates: list[BlockSite] = []
    for i, tok in enumerate(tokens):
        hit = codebook.lookup(tok)
        if hit is None:
            continue
        group, _ = hit
        if group.guard_next is not None and (
            i + 1 >= len(tokens) or tokens[i + 1] not in group.guard_next
        ):
            continue
        candidates.append(BlockSite(i, group))

    if not candidates:
        return BlockResolution(tokens, ())

    space = 1
    for c in candidates:
        space *= len(c.group.words)
    if space > MAX_ASSIGNMENTS:
        return BlockResolution(tokens, ())

    for assignment in product(*(range(len(c.group.words)) for c in candidates)):
        expected = list(tokens)
        for site, variant in zip(candidates, assignment):
            expected[site.token_index] = site.group.words[variant]
        if session.cut("".join(expected)) != tuple(expected):
            return BlockResolution(tokens, ())

    return BlockResolution(tokens, tuple(candidates))


@dataclass(frozen=True)
class TextSite:
    """全文坐标系下的一个载体位点。start 为原文字符偏移。"""

    start: int
    word: str
    group: Group
    canonical_index: int

    @property
    def bits_per_site(self) -> int:
        return self.group.bits_per_site

    @property
    def end(self) -> int:
        return self.start + len(self.word)


def enumerate_sites(session: TokenSession, text: str) -> list[TextSite]:
    """按文本顺序枚举全部可用载体位点（嵌入/提取两侧共用）。"""
    sites: list[TextSite] = []
    for seg in split_blocks(text):
        if not seg.is_han:
            continue
        res = resolve_block(session, seg.text)
        if not res.sites:
            continue
        offsets: list[int] = []
        pos = seg.start
        for tok in res.tokens:
            offsets.append(pos)
            pos += len(tok)
        for bs in res.sites:
            word = res.tokens[bs.token_index]
            _, canonical_index = session.codebook.lookup(word)
            sites.append(
                TextSite(offsets[bs.token_index], word, bs.group, canonical_index)
            )
    return sites
