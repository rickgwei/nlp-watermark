"""帧恢复：对齐搜索 + 模 L 折叠重建 + 多数投票 + 置信度。

发射端把白化帧在全部位点上首尾相接周期重复，因此位点 bit 流中
全局位置 p 携带 frame[p mod L] ⊕ ks[p mod L]。片段的起点相位未知，
恢复算法：

1. 对齐搜索：对每个假设帧起点 o（局部下标），从 b[o..o+8) 去白化
   读出 LEN，得假设帧长 L̂ = (LEN+2)×8；
2. 模 L̂ 折叠：片段内下标 x 的帧内相位 = (x − o) mod L̂（对 x < o 同样
   成立——帧是周期的），逐相位去白化后多数投票重建整帧。片段连续
   ⇒ 只要 m ≥ L̂ 就能覆盖全部相位，不要求存在单个连续完整副本；
3. 折叠出的 LEN 必须与假设一致，CRC + UTF-8 双重校验通过才算候选；
4. 假设按 (o mod L̂, L̂) 去重（同余假设折叠结果完全相同）。主循环读
   不到连续 LEN 的尾部残余相位（o > m−8），在无候选时用「枚举 L̂ +
   折叠自证」兜底覆盖；
5. 置信度：fp_estimate ≈ 尝试假设数 × 2⁻⁸ × 2^−(超出一个帧长的一致
   bit 数)——CRC 门 8 bit，加上首个完整副本之外每个一致 bit 在零假设
   下各贡献 1/2。UTF-8 合法性过滤会进一步降低误报，此处未计入
   （估计偏保守）。
"""

from __future__ import annotations

from dataclasses import dataclass

from .errors import ExtractionError
from .framing import (
    FRAME_OVERHEAD_BYTES,
    FrameCRCMismatch,
    FrameTruncated,
    MAX_PAYLOAD_BYTES,
    MIN_FRAME_BITS,
    decode_frame,
    frame_bits_len,
)
from .keying import KeySchedule

MAX_FRAME_BITS = (MAX_PAYLOAD_BYTES + FRAME_OVERHEAD_BYTES) * 8


@dataclass(frozen=True)
class RecoveredFrame:
    payload: bytes
    frame_bits: int
    offset: int  # 帧起点相位（归一化到 [0, frame_bits)）
    copies: float
    agreement: float
    fp_estimate: float
    confidence: str
    hypotheses_tried: int


def _confidence_label(fp: float) -> str:
    if fp < 1e-6:
        return "高"
    if fp < 1e-2:
        return "中"
    return "低"


def recover_frame(
    bits: list[int], ks: KeySchedule, *, sites_found: int = 0
) -> RecoveredFrame:
    """从（可能不完整的）位点 bit 流恢复帧。失败抛 ExtractionError。"""
    m = len(bits)
    if m < MIN_FRAME_BITS:
        raise ExtractionError(
            "insufficient_bits",
            f"位点 bit 数 {m} 不足最小帧长 {MIN_FRAME_BITS}",
            sites_found=sites_found,
            bits_found=m,
        )

    ks_bits = ks.keystream(MAX_FRAME_BITS)
    seen: set[tuple[int, int]] = set()
    tried = 0
    # payload -> (agreement, copies, offset, frame_bits)
    candidates: dict[bytes, tuple[float, float, int, int]] = {}

    def attempt(o: int, frame_len: int) -> None:
        nonlocal tried
        if frame_len < MIN_FRAME_BITS or frame_len > MAX_FRAME_BITS or frame_len > m:
            return
        o_norm = o % frame_len
        key = (o_norm, frame_len)
        if key in seen:
            return
        seen.add(key)
        tried += 1
        ones = [0] * frame_len
        totals = [0] * frame_len
        for x in range(m):
            phase = (x - o_norm) % frame_len
            ones[phase] += bits[x] ^ ks_bits[phase]
            totals[phase] += 1
        frame = [1 if ones[p] * 2 > totals[p] else 0 for p in range(frame_len)]
        try:
            payload = decode_frame(frame)
        except (FrameTruncated, FrameCRCMismatch):
            return
        if frame_bits_len(len(payload)) != frame_len:
            return  # 折叠出的 LEN 与假设帧长不一致
        try:
            payload.decode("utf-8")
        except UnicodeDecodeError:
            return
        agree = sum(
            1
            for x in range(m)
            if bits[x] ^ ks_bits[(x - o_norm) % frame_len]
            == frame[(x - o_norm) % frame_len]
        ) / m
        copies = m / frame_len
        prev = candidates.get(payload)
        if prev is None or (agree, copies) > (prev[0], prev[1]):
            candidates[payload] = (agree, copies, o_norm, frame_len)

    def read_len(o: int) -> int:
        n = 0
        for j in range(8):
            n = (n << 1) | (bits[o + j] ^ ks_bits[j])
        return n

    # 主循环：能连续读出 LEN 的全部假设起点
    for o in range(min(m - 8 + 1, MAX_FRAME_BITS)):
        attempt(o, frame_bits_len(read_len(o)))

    # 兜底：尾部残余相位（o > m-8 时 LEN 无法连续读出）——枚举帧长，
    # 折叠出的 LEN 自证假设是否成立
    if not candidates:
        for o in range(max(0, m - 8 + 1), m):
            for frame_len in range(MIN_FRAME_BITS, min(m, MAX_FRAME_BITS) + 1, 8):
                attempt(o, frame_len)

    if not candidates:
        if tried == 0:
            raise ExtractionError(
                "insufficient_bits",
                f"{m} bit 中没有任何帧长假设可完成折叠重建（片段过短）",
                sites_found=sites_found,
                bits_found=m,
            )
        raise ExtractionError(
            "crc_mismatch",
            f"尝试了 {tried} 个对齐假设，均未通过 CRC/UTF-8 校验。可能原因："
            f"文本无水印、seed 不匹配、篡改过重，或片段过短"
            f"（本片段仅 {m} bit，若原载荷帧长超过 {m} bit 则无法恢复；"
            f"帧长 = (载荷字节数+2)×8）",
            sites_found=sites_found,
            bits_found=m,
        )

    payload, (agree, copies, o_norm, frame_len) = max(
        candidates.items(), key=lambda kv: (kv[1][0], kv[1][1])
    )
    extra_bits = max(0, round(agree * m) - frame_len)
    fp = min(1.0, tried * 2.0**-8 * 2.0**-extra_bits)
    return RecoveredFrame(
        payload=payload,
        frame_bits=frame_len,
        offset=o_norm,
        copies=copies,
        agreement=agree,
        fp_estimate=fp,
        confidence=_confidence_label(fp),
        hypotheses_tried=tried,
    )
