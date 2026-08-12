"""代码码本：标识符同义组 + 注释英文词同义组，附带注释中文码本。

码本 JSON 格式（nlp-watermark-codebook-code/1）：
{
  "format": "nlp-watermark-codebook-code/1", "name": "...", "version": "...",
  "identifier_groups": [{"id": "idx", "words": ["idx", "index"]}, ...],
  "comment_en_groups": [{"id": "init", "words": ["init", "initialize"]}, ...]
}

组内 words 的列表顺序即规范顺序，变体规范索引 = 列表下标。
加载时强制校验（违规抛 CodebookError）：
  1. 每节内任一词只属一个组、组 id 唯一（两节之间允许重叠——三种载体
     词法上互不相交，keying 侧再用 kind 前缀区分）；
  2. 组大小为 2^k（k>=1）且组内无重复；
  3. 标识符词匹配 ^[a-z_][a-z0-9_]*$、长度>=2，且不是 Python 关键字/
     软关键字/内建名/字符串前缀组合（防改名后与后随字面量粘连）；
  4. 注释英文词匹配 ^[a-z]+$、长度>=2，且不是 pragma 关键词（防替换
     制造/破坏 "# type:"、"# noqa" 等工具注释——pragma 判定必须是
     指派不变量）。
"""

from __future__ import annotations

import builtins
import hashlib
import json
import keyword
import re
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from ..codebook import Codebook, Group, default_codebook
from ..errors import CodebookError

FORMAT_ID_CODE = "nlp-watermark-codebook-code/1"

_IDENT_RE = re.compile(r"^[a-z_][a-z0-9_]*$")
_EN_WORD_RE = re.compile(r"^[a-z]+$")
# 改名后可能与后随字符串字面量粘成前缀的组合（防御性拒绝；合法源码
# 中 NAME 与字符串本就不相邻，此规则只是廉价保险）。
_STRING_PREFIXES = frozenset({"fr", "rf", "br", "rb", "tr", "rt", "bf", "fb"})
# 工具注释关键词：作为码本词会让替换改变 pragma 判定，必须拒绝。
PRAGMA_WORDS = frozenset(
    {"type", "noqa", "coding", "pylint", "mypy", "ruff", "isort", "fmt",
     "pragma", "nosec"}
)
_IDENT_DENY = (
    frozenset(keyword.kwlist) | frozenset(keyword.softkwlist)
    | frozenset(dir(builtins)) | _STRING_PREFIXES
)


@dataclass(frozen=True)
class CodeCodebook:
    """代码场景码本：id（标识符）/ en（注释英文）/ zh（注释中文）三节。"""

    name: str
    version: str
    sha256: str  # 仅代码码本 JSON 的哈希；zh 码本另有 zh.sha256
    identifier_groups: tuple[Group, ...]
    comment_en_groups: tuple[Group, ...]
    zh: Codebook
    id_word_to_group: dict[str, tuple[Group, int]] = field(repr=False)
    en_word_to_group: dict[str, tuple[Group, int]] = field(repr=False)

    @classmethod
    def from_dict(
        cls,
        data: dict,
        *,
        zh: Codebook | None = None,
        raw_bytes: bytes | None = None,
    ) -> "CodeCodebook":
        if data.get("format") != FORMAT_ID_CODE:
            raise CodebookError(
                f"码本 format 字段应为 {FORMAT_ID_CODE!r}，实际为 {data.get('format')!r}"
            )
        violations: list[str] = []

        def parse_section(
            key: str, word_check
        ) -> tuple[tuple[Group, ...], dict[str, tuple[Group, int]]]:
            groups: list[Group] = []
            word_to_group: dict[str, tuple[Group, int]] = {}
            seen_ids: set[str] = set()
            for i, entry in enumerate(data.get(key, [])):
                gid = entry.get("id")
                words = entry.get("words", [])
                if not gid or not isinstance(gid, str):
                    violations.append(f"{key} 第 {i} 组缺少有效 id")
                    continue
                if gid in seen_ids:
                    violations.append(f"{key} 组 id 重复：{gid}")
                seen_ids.add(gid)

                n = len(words)
                if n < 2 or (n & (n - 1)) != 0:  # 规则 2
                    violations.append(f"{key} 组 {gid}：词数 {n} 不是 2 的幂（且需 >=2）")
                if len(set(words)) != n:
                    violations.append(f"{key} 组 {gid}：组内有重复词")

                group = Group(id=gid, words=tuple(words), guard_next=None)
                for wi, w in enumerate(words):
                    word_check(gid, w)
                    if w in word_to_group:  # 规则 1
                        violations.append(
                            f"{key} 词 {w!r} 同时属于组 {word_to_group[w][0].id} 和 {gid}"
                        )
                    else:
                        word_to_group[w] = (group, wi)
                groups.append(group)
            return tuple(groups), word_to_group

        def check_ident(gid: str, w: str) -> None:
            if not isinstance(w, str) or not _IDENT_RE.match(w) or len(w) < 2:
                violations.append(
                    f"identifier_groups 组 {gid}：词 {w!r} 不是长度>=2 的小写标识符"
                )
                return
            if w in _IDENT_DENY:  # 规则 3
                violations.append(
                    f"identifier_groups 组 {gid}：词 {w!r} 是关键字/内建名/字符串前缀"
                )

        def check_en(gid: str, w: str) -> None:
            if not isinstance(w, str) or not _EN_WORD_RE.match(w) or len(w) < 2:
                violations.append(
                    f"comment_en_groups 组 {gid}：词 {w!r} 不是长度>=2 的纯小写字母词"
                )
                return
            if w in PRAGMA_WORDS:  # 规则 4
                violations.append(
                    f"comment_en_groups 组 {gid}：词 {w!r} 是 pragma 关键词"
                )

        identifier_groups, id_map = parse_section("identifier_groups", check_ident)
        comment_en_groups, en_map = parse_section("comment_en_groups", check_en)

        if violations:
            detail = "\n".join(f"  - {v}" for v in violations)
            raise CodebookError(
                f"代码码本校验失败，共 {len(violations)} 处违规：\n{detail}", violations
            )

        digest = hashlib.sha256(
            raw_bytes
            if raw_bytes is not None
            else json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        return cls(
            name=data.get("name", "unnamed"),
            version=data.get("version", "0"),
            sha256=digest,
            identifier_groups=identifier_groups,
            comment_en_groups=comment_en_groups,
            zh=zh if zh is not None else default_codebook(),
            id_word_to_group=id_map,
            en_word_to_group=en_map,
        )

    @classmethod
    def load(cls, path: str | Path, *, zh: Codebook | None = None) -> "CodeCodebook":
        raw = Path(path).read_bytes()
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            raise CodebookError(f"码本 JSON 解析失败：{e}") from e
        return cls.from_dict(data, zh=zh, raw_bytes=raw)


_default_cache: CodeCodebook | None = None


def default_code_codebook(zh: Codebook | None = None) -> CodeCodebook:
    """加载内置代码码本；zh 为 None 时用内置中文码本并缓存。"""
    global _default_cache
    if zh is None:
        if _default_cache is None:
            raw = (
                resources.files("nlp_watermark")
                .joinpath("data/codebook_code.json")
                .read_bytes()
            )
            _default_cache = CodeCodebook.from_dict(json.loads(raw), raw_bytes=raw)
        return _default_cache
    raw = resources.files("nlp_watermark").joinpath("data/codebook_code.json").read_bytes()
    return CodeCodebook.from_dict(json.loads(raw), zh=zh, raw_bytes=raw)
