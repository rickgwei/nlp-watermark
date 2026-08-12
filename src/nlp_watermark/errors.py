"""nlp-watermark 异常层次。失败一律抛异常，不用状态标志。"""

from __future__ import annotations


class NlpWatermarkError(Exception):
    """所有 nlp-watermark 异常的基类。"""


class CodebookError(NlpWatermarkError):
    """码本文件无效。violations 携带全部违规明细。"""

    def __init__(self, message: str, violations: list[str] | None = None):
        super().__init__(message)
        self.violations: list[str] = violations or []


class PayloadTooLargeError(NlpWatermarkError):
    """载荷超过 255 字节（LEN 为 8 bit）。"""

    def __init__(self, size: int):
        super().__init__(f"载荷 {size} 字节，超过上限 255 字节")
        self.size = size


class CapacityError(NlpWatermarkError):
    """文本可用位点不足以嵌入一个完整帧。"""

    def __init__(self, needed_bits: int, available_bits: int):
        super().__init__(
            f"容量不足：需要 {needed_bits} bit，文本仅有 {available_bits} bit 可用位点"
        )
        self.needed_bits = needed_bits
        self.available_bits = available_bits


class SelfCheckError(NlpWatermarkError):
    """嵌入后自校验失败。按设计不应发生，触发即为 bug 或环境漂移（jieba 版本/码本被改）。"""


class SourceParseError(NlpWatermarkError):
    """Python 源码词法分析失败（嵌入/分析端要求完整源码；提取端容错不抛此错）。"""


class ExtractionError(NlpWatermarkError):
    """提取失败。reason ∈ {no_sites, insufficient_bits, crc_mismatch}。"""

    def __init__(self, reason: str, message: str, *,
                 sites_found: int = 0, bits_found: int = 0):
        super().__init__(message)
        self.reason = reason
        self.sites_found = sites_found
        self.bits_found = bits_found
