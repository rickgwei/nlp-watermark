"""代码水印场景：Python 源码的标识符/注释同义替换水印。

三种载体位点合并为一条 bit 流：
  id — 标识符同义组改名（idx↔index 等，一个不同名标识符 = 一个位点）；
  en — 注释内英文词同义替换（init↔initialize 等）；
  zh — 注释内中文词同义替换（复用文本场景的 jieba 引擎与中文码本）。
帧编码 / 密钥调度 / 片段恢复与文本场景共用同一套模块。
"""

from .codebook import CodeCodebook, default_code_codebook
from .embed import analyze_code, embed_code
from .extract import extract_code

__all__ = [
    "embed_code",
    "extract_code",
    "analyze_code",
    "CodeCodebook",
    "default_code_codebook",
]
