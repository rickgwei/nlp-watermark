"""Python 源码词法：精确字符坐标 + 标识符出现处分类 + 注释提取。

坐标：tokenize 给出 (行, 列)，行切分与 io.StringIO.readline 一致（只按
\\n 切），据此累加行长得到精确字符偏移——绝不使用 untokenize，所有改写
走原字符串 span 拼接，保证除替换点外逐字符不变。

出现处分类（plain 判定）：一个 NAME 出现处是「平凡」的，当且仅当它
不落在以下任何上下文中：
  - import/from 逻辑行内（import 名是跨模块 API）；
  - `.` 之后（属性访问，如 str.index 绝不能碰）；
  - def/class 与其参数括号之间（函数/类名与 PEP 695 类型参数）；
  - def 参数括号内的任何位置（故意保守：注解、默认值表达式一并排除）；
  - lambda 参数段（lambda 到同层 `:` 之间）；
  - 关键字实参 / f-string 调试符：NAME 后紧跟 `=`（恰为单等号）且最内层
    未闭括号是 `(`（调用 kwarg）或 `{`（f"{x=}" 调试符——改名会改变
    程序输出文本）。顶层 `x = 1` 与 `x: int = 1` 深度为 0，仍是平凡。

分类只依赖关键字/运算符/括号 token——它们永不被改写，因此分类结果
是指派不变量：对水印后源码重新分类，每个出现处的判定不变。

pragma 注释（整条跳过，嵌入/提取两侧同判）：shebang、PEP 263 coding
声明、以工具关键词开头的注释（type:/noqa/pylint/mypy:/ruff:/isort:/
fmt:/pragma/nosec）。替换不产生换行 ⇒ 行号恒定；pragma 关键词被码本
校验拒绝 ⇒ 替换不会制造或破坏 pragma 前缀。
"""

from __future__ import annotations

import io
import keyword
import re
import tokenize
from dataclasses import dataclass

from ..errors import SourceParseError

_PRAGMA_RE = re.compile(
    r"^#\s*(type:|noqa\b|coding[:=]|pylint\b|mypy:|ruff:|isort:|fmt:|pragma\b|nosec\b)"
)
_CODING_RE = re.compile(r"coding[:=]")

_SKIP_TYPES = frozenset(
    {tokenize.COMMENT, tokenize.NL, tokenize.INDENT, tokenize.DEDENT}
)


@dataclass(frozen=True)
class NameOccurrence:
    """一个 NAME token 出现处。start/end 为源码字符偏移 [start, end)。"""

    word: str
    start: int
    end: int
    plain: bool


@dataclass(frozen=True)
class CommentToken:
    """一条注释。text 含 '#'；start 为源码字符偏移。"""

    text: str
    start: int
    is_pragma: bool


@dataclass(frozen=True)
class LexedSource:
    """词法结果。complete=False 表示容错模式下 tokenize 中途出错（片段）。"""

    names: tuple[NameOccurrence, ...]
    comments: tuple[CommentToken, ...]
    complete: bool


def _collect(
    source: str, *, strict: bool
) -> tuple[list[tokenize.TokenInfo], list[int], bool]:
    """收集全部 token 与行偏移表。strict 失败抛 SourceParseError。"""
    lines = io.StringIO(source).readlines()
    offsets = [0]
    for ln in lines:
        offsets.append(offsets[-1] + len(ln))

    toks: list[tokenize.TokenInfo] = []
    complete = True
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            toks.append(tok)
    except (tokenize.TokenError, SyntaxError, ValueError) as e:
        if strict:
            raise SourceParseError(f"Python 词法分析失败：{e}") from e
        complete = False
    return toks, offsets, complete


def _abs(offsets: list[int], pos: tuple[int, int]) -> int:
    row, col = pos
    return offsets[row - 1] + col


def _classify_names(
    sig: list[tokenize.TokenInfo], offsets: list[int]
) -> list[NameOccurrence]:
    """对显著 token 序列做单遍状态机分类（含一步前瞻判 kwarg）。"""
    names: list[NameOccurrence] = []
    bracket: list[str] = []          # 未闭括号栈
    in_import = False                # 当前逻辑行是 import/from 行
    line_start = True                # 下一个显著 token 是否为逻辑行首
    pending: str | None = None       # 刚见到 def/class，尚未进入参数括号/行体
    def_depth: int | None = None     # def 参数括号的栈深（含该括号）
    lambda_depths: list[int] = []    # 未见到 `:` 的 lambda 参数段栈深
    prev: tokenize.TokenInfo | None = None

    n = len(sig)
    for i, tok in enumerate(sig):
        ttype, tstr = tok.type, tok.string

        if ttype == tokenize.NEWLINE:
            in_import = False
            pending = None
            line_start = True
            prev = tok
            continue

        starts_line = line_start
        line_start = False

        if ttype == tokenize.OP:
            if tstr in "([{":
                bracket.append(tstr)
                if tstr == "(" and pending == "def":
                    def_depth = len(bracket)
                    pending = None
                elif pending == "class":
                    pending = None
            elif tstr in ")]}":
                if bracket:
                    bracket.pop()
                if def_depth is not None and len(bracket) < def_depth:
                    def_depth = None
            elif tstr == ":":
                if lambda_depths and lambda_depths[-1] == len(bracket):
                    lambda_depths.pop()
                if pending == "class":
                    pending = None
            elif tstr == ";":
                in_import = False
                pending = None
        elif ttype == tokenize.NAME:
            if keyword.iskeyword(tstr):
                if starts_line and tstr in ("import", "from"):
                    in_import = True
                elif tstr in ("def", "class"):
                    pending = tstr
                elif tstr == "lambda":
                    lambda_depths.append(len(bracket))
            else:
                after_dot = (
                    prev is not None
                    and prev.type == tokenize.OP
                    and prev.string == "."
                )
                nxt = sig[i + 1] if i + 1 < n else None
                kwarg_like = (
                    nxt is not None
                    and nxt.type == tokenize.OP
                    and nxt.string == "="
                    and bool(bracket)
                    and bracket[-1] in "({"
                )
                plain = not (
                    in_import
                    or after_dot
                    or pending is not None
                    or def_depth is not None
                    or lambda_depths
                    or kwarg_like
                )
                names.append(
                    NameOccurrence(
                        tstr, _abs(offsets, tok.start), _abs(offsets, tok.end), plain
                    )
                )
        prev = tok
    return names


def _collect_comments(
    toks: list[tokenize.TokenInfo], offsets: list[int]
) -> list[CommentToken]:
    comments: list[CommentToken] = []
    for tok in toks:
        if tok.type != tokenize.COMMENT:
            continue
        row = tok.start[0]
        text = tok.string
        is_pragma = (
            (row == 1 and text.startswith("#!"))
            or (row <= 2 and _CODING_RE.search(text) is not None)
            or _PRAGMA_RE.match(text) is not None
        )
        comments.append(CommentToken(text, _abs(offsets, tok.start), is_pragma))
    return comments


def lex_source(source: str, *, strict: bool = True) -> LexedSource:
    """词法分析源码。strict=True 供嵌入/分析（失败抛 SourceParseError），
    strict=False 供提取（容错，尽力返回出错前的 token）。"""
    toks, offsets, complete = _collect(source, strict=strict)
    sig = [t for t in toks if t.type not in _SKIP_TYPES]
    return LexedSource(
        names=tuple(_classify_names(sig, offsets)),
        comments=tuple(_collect_comments(toks, offsets)),
        complete=complete,
    )
