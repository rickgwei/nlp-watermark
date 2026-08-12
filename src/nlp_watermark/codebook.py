"""同义替换码本：加载、校验、查询。

码本 JSON 格式（nlp-watermark-codebook/1）：
{
  "format": "nlp-watermark-codebook/1", "name": "...", "version": "...",
  "groups": [
    {"id": "adv-01", "words": ["确实", "的确"]},
    {"id": "clf-01", "words": ["笼", "屉"],
     "guard": {"type": "next_word_in", "list": ["包子", ...]}}
  ]
}

组内 words 的列表顺序即规范顺序，变体规范索引 = 列表下标。
加载时强制校验（违规抛 CodebookError）：
  1. 任一词只属一个组；
  2. 所有词（含 guard 白名单词）仅含汉字 [一-鿕]；
  3. guard 白名单词与任何组词零交集（保证 guard 判定是指派不变量）；
  4. 组大小为 2^k（k>=1）且组内无重复；
  5. 单字词所在组必须带 guard。
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from .errors import CodebookError

FORMAT_ID = "nlp-watermark-codebook/1"
_HAN_RE = re.compile(r"^[一-鿕]+$")


@dataclass(frozen=True)
class Group:
    id: str
    words: tuple[str, ...]
    guard_next: frozenset[str] | None = None

    @property
    def bits_per_site(self) -> int:
        return (len(self.words) - 1).bit_length()


@dataclass(frozen=True)
class Codebook:
    name: str
    version: str
    groups: tuple[Group, ...]
    sha256: str
    word_to_group: dict[str, tuple[Group, int]] = field(repr=False)
    guard_words: frozenset[str] = field(repr=False)

    @property
    def all_words(self) -> list[str]:
        return [w for g in self.groups for w in g.words]

    @property
    def userdict_words(self) -> list[str]:
        """需要注入 jieba userdict 的全部词：组词 + guard 白名单词。"""
        return self.all_words + sorted(self.guard_words)

    def lookup(self, word: str) -> tuple[Group, int] | None:
        """word → (所属组, 规范索引)；不在码本中返回 None。"""
        return self.word_to_group.get(word)

    @classmethod
    def from_dict(cls, data: dict, *, raw_bytes: bytes | None = None) -> "Codebook":
        violations: list[str] = []
        if data.get("format") != FORMAT_ID:
            raise CodebookError(
                f"码本 format 字段应为 {FORMAT_ID!r}，实际为 {data.get('format')!r}"
            )
        groups: list[Group] = []
        word_to_group: dict[str, tuple[Group, int]] = {}
        guard_words: set[str] = set()
        seen_ids: set[str] = set()

        for i, entry in enumerate(data.get("groups", [])):
            gid = entry.get("id")
            words = entry.get("words", [])
            if not gid or not isinstance(gid, str):
                violations.append(f"第 {i} 组缺少有效 id")
                continue
            if gid in seen_ids:
                violations.append(f"组 id 重复：{gid}")
            seen_ids.add(gid)

            n = len(words)
            if n < 2 or (n & (n - 1)) != 0:  # 规则 4：2^k 且 k>=1
                violations.append(f"组 {gid}：词数 {n} 不是 2 的幂（且需 >=2）")
            if len(set(words)) != n:
                violations.append(f"组 {gid}：组内有重复词")

            guard_next: frozenset[str] | None = None
            guard = entry.get("guard")
            if guard is not None:
                if guard.get("type") != "next_word_in" or not guard.get("list"):
                    violations.append(f"组 {gid}：guard 仅支持非空 next_word_in")
                else:
                    guard_next = frozenset(guard["list"])
                    for w in guard_next:
                        if not _HAN_RE.match(w):  # 规则 2（guard 词）
                            violations.append(f"组 {gid}：guard 词 {w!r} 含非汉字")
                    guard_words |= guard_next

            group = Group(id=gid, words=tuple(words), guard_next=guard_next)
            for idx, w in enumerate(words):
                if not _HAN_RE.match(w):  # 规则 2
                    violations.append(f"组 {gid}：词 {w!r} 含非汉字")
                if len(w) == 1 and guard_next is None:  # 规则 5
                    violations.append(f"组 {gid}：单字词 {w!r} 所在组必须带 guard")
                if w in word_to_group:  # 规则 1
                    violations.append(
                        f"词 {w!r} 同时属于组 {word_to_group[w][0].id} 和 {gid}"
                    )
                else:
                    word_to_group[w] = (group, idx)
            groups.append(group)

        overlap = guard_words & set(word_to_group)  # 规则 3
        for w in sorted(overlap):
            violations.append(f"guard 白名单词 {w!r} 同时是组词，违反零交集约束")

        if violations:
            detail = "\n".join(f"  - {v}" for v in violations)
            raise CodebookError(
                f"码本校验失败，共 {len(violations)} 处违规：\n{detail}", violations
            )

        digest = hashlib.sha256(
            raw_bytes
            if raw_bytes is not None
            else json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        return cls(
            name=data.get("name", "unnamed"),
            version=data.get("version", "0"),
            groups=tuple(groups),
            sha256=digest,
            word_to_group=word_to_group,
            guard_words=frozenset(guard_words),
        )

    @classmethod
    def load(cls, path: str | Path) -> "Codebook":
        raw = Path(path).read_bytes()
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            raise CodebookError(f"码本 JSON 解析失败：{e}") from e
        return cls.from_dict(data, raw_bytes=raw)


_default_cache: Codebook | None = None


def default_codebook() -> Codebook:
    """加载并缓存内置码本。"""
    global _default_cache
    if _default_cache is None:
        raw = (
            resources.files("nlp_watermark").joinpath("data/codebook_core.json").read_bytes()
        )
        _default_cache = Codebook.from_dict(json.loads(raw), raw_bytes=raw)
    return _default_cache
