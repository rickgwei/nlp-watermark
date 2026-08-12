"""水印嵌入：循环重复嵌入 + 强制自校验。"""

from __future__ import annotations

from .codebook import Codebook, default_codebook
from .engine import enumerate_sites
from .errors import CapacityError, SelfCheckError, NlpWatermarkError
from .extract import extract
from .framing import FRAME_OVERHEAD_BYTES, encode_frame
from .keying import DEFAULT_SEED, KeySchedule
from .results import CapacityReport, EmbedResult, Site
from .tokenizer import get_session


def _payload_bytes(payload: str | bytes) -> bytes:
    if isinstance(payload, str):
        return payload.encode("utf-8")
    data = bytes(payload)
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise ValueError("bytes 载荷必须是合法 UTF-8（提取端以此过滤误报）") from e
    return data


def embed(
    text: str,
    payload: str | bytes,
    *,
    seed: str = DEFAULT_SEED,
    codebook: Codebook | None = None,
) -> EmbedResult:
    """把载荷嵌入文本。容量不足抛 CapacityError，自校验失败抛 SelfCheckError。"""
    cb = codebook if codebook is not None else default_codebook()
    session = get_session(cb)
    ks = KeySchedule(seed)
    data = _payload_bytes(payload)
    frame = encode_frame(data)
    frame_len = len(frame)

    sites = enumerate_sites(session, text)
    capacity = sum(s.bits_per_site for s in sites)
    if capacity < frame_len:
        raise CapacityError(needed_bits=frame_len, available_bits=capacity)

    out_parts: list[str] = []
    out_len = 0
    cursor = 0
    p = 0  # 全局 bit 计数器：位置 p 发射 frame[p mod L] ⊕ ks[p mod L]
    site_records: list[Site] = []
    for s in sites:
        gap = text[cursor:s.start]
        out_parts.append(gap)
        out_len += len(gap)
        k = s.bits_per_site
        value = 0
        bit_str = ""
        for _ in range(k):
            phase = p % frame_len
            emitted = ks.whiten_bit(frame[phase], phase)
            value = (value << 1) | emitted
            bit_str += str(emitted)
            p += 1
        chosen = s.group.words[value ^ ks.group_mask(s.group.id, k)]
        site_records.append(
            Site(
                group_id=s.group.id,
                original=s.word,
                chosen=chosen,
                span_in=(s.start, s.end),
                span_out=(out_len, out_len + len(chosen)),
                bits=bit_str,
            )
        )
        out_parts.append(chosen)
        out_len += len(chosen)
        cursor = s.end
    out_parts.append(text[cursor:])
    out_text = "".join(out_parts)

    # 防御纵深：对输出完整跑一遍提取，载荷必须一致。
    # 按设计不应触发，触发即是 bug 或环境漂移（jieba 版本 / 码本被改）。
    try:
        check = extract(out_text, seed=seed, codebook=cb)
    except NlpWatermarkError as e:
        raise SelfCheckError(f"自校验提取失败：{e}") from e
    if check.payload != data:
        raise SelfCheckError(
            f"自校验载荷不一致：嵌入 {data!r}，提取 {check.payload!r}"
        )

    return EmbedResult(
        text=out_text,
        sites=tuple(site_records),
        capacity_bits=capacity,
        used_bits=capacity,
        frame_bits=frame_len,
        copies_embedded=capacity / frame_len,
        payload_bytes=data,
    )


def analyze(
    text: str,
    *,
    codebook: Codebook | None = None,
) -> CapacityReport:
    """容量与位点报告（不修改文本，与 seed 无关）。"""
    cb = codebook if codebook is not None else default_codebook()
    session = get_session(cb)
    sites = enumerate_sites(session, text)
    capacity = sum(s.bits_per_site for s in sites)
    return CapacityReport(
        capacity_bits=capacity,
        max_payload_bytes=min(255, capacity // 8 - FRAME_OVERHEAD_BYTES),
        sites=tuple(
            Site(
                group_id=s.group.id,
                original=s.word,
                chosen=s.word,
                span_in=(s.start, s.end),
                span_out=(s.start, s.end),
                bits=None,
            )
            for s in sites
        ),
    )
