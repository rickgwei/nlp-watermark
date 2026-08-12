"""nlp-watermark：语义保持型文本/代码水印。

中文文本场景：同义词/等价词替换嵌入水印 bit，盲提取还原；支持碎片提取
（置信度报告）与 seed 密钥（错误 seed 提取不出水印）。
代码场景：Python 源码的标识符改名（idx↔index）与注释同义替换（中文词
复用文本引擎、英文词用代码码本）承载同一套帧编码与恢复管线。
"""

from .codebook import Codebook, default_codebook
from .embed import analyze, embed
from .errors import (
    CapacityError,
    CodebookError,
    ExtractionError,
    PayloadTooLargeError,
    SelfCheckError,
    SourceParseError,
    NlpWatermarkError,
)
from .extract import extract
from .keying import DEFAULT_SEED
from .results import CapacityReport, EmbedResult, ExtractResult, Site

# 代码场景依赖上面的兄弟模块，须在其后导入。
from .code import (  # noqa: E402
    CodeCodebook,
    analyze_code,
    default_code_codebook,
    embed_code,
    extract_code,
)

__all__ = [
    "embed",
    "extract",
    "analyze",
    "embed_code",
    "extract_code",
    "analyze_code",
    "Codebook",
    "default_codebook",
    "CodeCodebook",
    "default_code_codebook",
    "DEFAULT_SEED",
    "Site",
    "EmbedResult",
    "ExtractResult",
    "CapacityReport",
    "NlpWatermarkError",
    "CodebookError",
    "PayloadTooLargeError",
    "CapacityError",
    "SelfCheckError",
    "SourceParseError",
    "ExtractionError",
]
