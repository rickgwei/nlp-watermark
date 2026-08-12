"""自建分块 + jieba 确定性分词会话。

分块：用显式正则 [一-鿕]+ 把文本切成「汉字块」，非汉字内容（标点、空格、
拉丁、数字、emoji）原样透传、永不参与水印。每个块单独送 jieba 分词。
块划分不依赖 jieba 内部行为；码本词全为纯汉字 ⇒ 替换不改变块坐标系。

分词：jieba.Tokenizer 独立实例（不污染全局），cut(HMM=False)（纯词典
DAG 最大概率路径，确定性）。码本词 + guard 白名单词经唯一入口注入
userdict（add_word + suggest_freq(tune=True)），保证嵌入/提取两侧词典
状态一致。
"""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass

with warnings.catch_warnings():
    # jieba 0.42.1 在 Python 3.14 下有无害的正则转义 SyntaxWarning
    warnings.simplefilter("ignore", SyntaxWarning)
    import jieba

from .codebook import Codebook

_HAN_BLOCK_RE = re.compile(r"[一-鿕]+")

jieba.setLogLevel(60)  # 静默 "Building prefix dict" 等日志


@dataclass(frozen=True)
class Segment:
    """文本的一个片段：汉字块（参与水印）或透传段。start 为原文字符偏移。"""

    text: str
    is_han: bool
    start: int


def split_blocks(text: str) -> list[Segment]:
    """把文本切成汉字块与透传段的交替序列（保序、无损拼接）。"""
    segments: list[Segment] = []
    pos = 0
    for m in _HAN_BLOCK_RE.finditer(text):
        if m.start() > pos:
            segments.append(Segment(text[pos:m.start()], False, pos))
        segments.append(Segment(m.group(), True, m.start()))
        pos = m.end()
    if pos < len(text):
        segments.append(Segment(text[pos:], False, pos))
    return segments


class TokenSession:
    """绑定一个码本的确定性 jieba 分词会话。

    嵌入与提取两侧都只经此入口初始化，词典状态逐字节一致。
    """

    def __init__(self, codebook: Codebook):
        self.codebook = codebook
        self._tk = jieba.Tokenizer()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            self._tk.initialize()
        # 按码本顺序注入，顺序确定 ⇒ 词频调整结果确定
        for word in codebook.userdict_words:
            self._tk.add_word(word)
            self._tk.suggest_freq(word, tune=True)
        self._cut_cache: dict[str, tuple[str, ...]] = {}

    def cut(self, han_block: str) -> tuple[str, ...]:
        """对一个纯汉字块分词（HMM=False，确定性）。结果缓存。"""
        cached = self._cut_cache.get(han_block)
        if cached is None:
            cached = tuple(self._tk.cut(han_block, HMM=False))
            self._cut_cache[han_block] = cached
        return cached


_session_cache: dict[str, TokenSession] = {}


def get_session(codebook: Codebook) -> TokenSession:
    """按码本内容（sha256）缓存分词会话，避免重复加载 jieba 词典。"""
    session = _session_cache.get(codebook.sha256)
    if session is None:
        session = TokenSession(codebook)
        _session_cache[codebook.sha256] = session
    return session
