"""公开结果数据类型。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Site:
    """一个载体位点（供 CLI/Web 高亮展示）。

    span_in / span_out 为该词在输入/输出文本中的字符区间 [start, end)。
    提取场景两者相同（都指输入文本）。bits 为该位点承载的发射 bit 串
    （已白化），分析场景为 None。
    """

    group_id: str
    original: str
    chosen: str
    span_in: tuple[int, int]
    span_out: tuple[int, int]
    bits: str | None


@dataclass(frozen=True)
class EmbedResult:
    text: str
    sites: tuple[Site, ...]
    capacity_bits: int
    used_bits: int
    frame_bits: int
    copies_embedded: float
    payload_bytes: bytes


@dataclass(frozen=True)
class ExtractResult:
    payload: bytes
    payload_text: str
    sites_read: tuple[Site, ...]
    frame_bits: int
    copies: float
    coverage: float
    agreement: float
    fp_estimate: float
    confidence: str  # "高" / "中" / "低"


@dataclass(frozen=True)
class CapacityReport:
    capacity_bits: int
    max_payload_bytes: int  # 可为负：表示连空载荷帧（16 bit）都放不下
    sites: tuple[Site, ...]
