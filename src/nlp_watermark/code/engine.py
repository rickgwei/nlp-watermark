"""代码位点枚举（嵌入/提取共用的核心）。

与中文场景同一原则：对称性靠「两边调同一个函数」——embed 与 extract
都调用 enumerate_code_sites，其结果对任何变体指派不变：

- id（标识符）：一个不同名标识符 = 一个逻辑位点（改名重写其全部出现
  处）。组可用规则「全平凡 + 独占存在」：① 恰好一个变体在文件中有
  NAME 出现；② 该变体的每次出现都平凡（见 lexer 分类器）；③ 其余变体
  零出现。满足则改名把全部出现处整体换成另一变体，得到的文件里新变体
  仍是唯一、全平凡的存在 ⇒ 提取端同判。若同组两个变体并存（改名会
  合并它们）或存在非平凡出现（部分改名会破坏语义），整组弃用。
- en（注释英文词）：位点 = 非 pragma 注释内、整体等于码本词的最大化
  字母串 [A-Za-z]+。变体全是纯小写字母且串是最大化的 ⇒ 替换不可能
  合并/分裂/新增/消灭其他串，枚举结构性不变，无需重枚举校验。
- zh（注释中文词）：逐条注释委托现有 engine.enumerate_sites（块级
  all-or-nothing 守卫已内置），把 span 偏移到文件绝对坐标。

三种载体读取的词法材料互不相交（NAME token / 注释内字母串 / 注释内
汉字块），任何一种的替换都不影响另两种的枚举；替换不含换行 ⇒ 行结构
恒定。合并位点按 anchor（标识符取首次出现位置）排序，替换是单调拼接
⇒ 输出中相对顺序不变。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..codebook import Group
from ..engine import enumerate_sites
from ..tokenizer import get_session
from .codebook import CodeCodebook
from .lexer import NameOccurrence, lex_source

KIND_ID = "id"
KIND_EN = "en"
KIND_ZH = "zh"

_EN_RUN_RE = re.compile(r"[A-Za-z]+")


@dataclass(frozen=True)
class CodeSite:
    """一个逻辑载体位点。spans 为升序互不相交的字符区间；en/zh 恰一个，
    id 为该标识符的全部出现处。anchor = spans[0][0]，用于全局排序。"""

    kind: str
    group: Group
    canonical_index: int
    word: str
    anchor: int
    spans: tuple[tuple[int, int], ...]

    @property
    def bits_per_site(self) -> int:
        return self.group.bits_per_site

    @property
    def keyed_group_id(self) -> str:
        """keying 用的命名空间化组 id，保证三节码本掩码互不冲突。"""
        return f"{self.kind}:{self.group.id}"


def _identifier_sites(
    names: tuple[NameOccurrence, ...], cb: CodeCodebook
) -> list[CodeSite]:
    occ_by_word: dict[str, list[NameOccurrence]] = {}
    for occ in names:
        occ_by_word.setdefault(occ.word, []).append(occ)

    sites: list[CodeSite] = []
    for group in cb.identifier_groups:
        present = [w for w in group.words if w in occ_by_word]
        if len(present) != 1:  # 规则 ①③：独占存在
            continue
        word = present[0]
        occs = occ_by_word[word]
        if not all(o.plain for o in occs):  # 规则 ②：全平凡
            continue
        spans = tuple((o.start, o.end) for o in occs)
        sites.append(
            CodeSite(
                kind=KIND_ID,
                group=group,
                canonical_index=group.words.index(word),
                word=word,
                anchor=spans[0][0],
                spans=spans,
            )
        )
    return sites


def enumerate_code_sites(
    source: str, cb: CodeCodebook, *, strict: bool = True
) -> list[CodeSite]:
    """按源码顺序枚举全部可用载体位点（嵌入/提取两侧共用）。"""
    lexed = lex_source(source, strict=strict)
    sites = _identifier_sites(lexed.names, cb)

    session = get_session(cb.zh)
    for comment in lexed.comments:
        if comment.is_pragma:
            continue
        for m in _EN_RUN_RE.finditer(comment.text):
            hit = cb.en_word_to_group.get(m.group())
            if hit is None:
                continue
            group, canonical_index = hit
            start = comment.start + m.start()
            sites.append(
                CodeSite(
                    kind=KIND_EN,
                    group=group,
                    canonical_index=canonical_index,
                    word=m.group(),
                    anchor=start,
                    spans=((start, comment.start + m.end()),),
                )
            )
        for ts in enumerate_sites(session, comment.text):
            start = comment.start + ts.start
            sites.append(
                CodeSite(
                    kind=KIND_ZH,
                    group=ts.group,
                    canonical_index=ts.canonical_index,
                    word=ts.word,
                    anchor=start,
                    spans=((start, start + len(ts.word)),),
                )
            )

    sites.sort(key=lambda s: s.anchor)
    return sites
