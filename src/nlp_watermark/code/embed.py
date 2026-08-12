"""代码水印嵌入：循环重复嵌入 + 强制自校验（与文本场景同一方案）。"""

from __future__ import annotations

from ..embed import _payload_bytes
from ..errors import CapacityError, SelfCheckError, NlpWatermarkError
from ..framing import FRAME_OVERHEAD_BYTES, encode_frame
from ..keying import DEFAULT_SEED, KeySchedule
from ..results import CapacityReport, EmbedResult, Site
from .codebook import CodeCodebook, default_code_codebook
from .engine import CodeSite, enumerate_code_sites
from .extract import extract_code


def _splice(
    source: str, edits: list[tuple[int, int, str, str, str | None, str]]
) -> tuple[str, list[Site]]:
    """按编辑列表 (start, end, original, chosen, bits, keyed_gid) 拼接输出，
    产出出现处级 Site 记录（span_out 为输出坐标）。区间必须互不相交。"""
    edits.sort(key=lambda e: e[0])
    out_parts: list[str] = []
    out_len = 0
    cursor = 0
    records: list[Site] = []
    for start, end, original, chosen, bits, gid in edits:
        if start < cursor:
            raise SelfCheckError(f"位点区间重叠：{start} < {cursor}")  # 防御性
        gap = source[cursor:start]
        out_parts.append(gap)
        out_len += len(gap)
        records.append(
            Site(
                group_id=gid,
                original=original,
                chosen=chosen,
                span_in=(start, end),
                span_out=(out_len, out_len + len(chosen)),
                bits=bits,
            )
        )
        out_parts.append(chosen)
        out_len += len(chosen)
        cursor = end
    out_parts.append(source[cursor:])
    return "".join(out_parts), records


def embed_code(
    source: str,
    payload: str | bytes,
    *,
    seed: str = DEFAULT_SEED,
    codebook: CodeCodebook | None = None,
) -> EmbedResult:
    """把载荷嵌入 Python 源码。容量不足抛 CapacityError，源码无法词法
    分析抛 SourceParseError，自校验失败抛 SelfCheckError。"""
    cb = codebook if codebook is not None else default_code_codebook()
    ks = KeySchedule(seed)
    data = _payload_bytes(payload)
    frame = encode_frame(data)
    frame_len = len(frame)

    sites = enumerate_code_sites(source, cb, strict=True)
    capacity = sum(s.bits_per_site for s in sites)
    if capacity < frame_len:
        raise CapacityError(needed_bits=frame_len, available_bits=capacity)

    edits: list[tuple[int, int, str, str, str | None, str]] = []
    p = 0  # 全局 bit 计数器：位置 p 发射 frame[p mod L] ⊕ ks[p mod L]
    for s in sites:
        k = s.bits_per_site
        value = 0
        bit_str = ""
        for _ in range(k):
            phase = p % frame_len
            emitted = ks.whiten_bit(frame[phase], phase)
            value = (value << 1) | emitted
            bit_str += str(emitted)
            p += 1
        chosen = s.group.words[value ^ ks.group_mask(s.keyed_group_id, k)]
        for start, end in s.spans:
            edits.append((start, end, s.word, chosen, bit_str, s.keyed_group_id))

    out_source, site_records = _splice(source, edits)

    # 防御纵深：对输出完整跑一遍提取，载荷必须一致。
    try:
        check = extract_code(out_source, seed=seed, codebook=cb)
    except NlpWatermarkError as e:
        raise SelfCheckError(f"自校验提取失败：{e}") from e
    if check.payload != data:
        raise SelfCheckError(
            f"自校验载荷不一致：嵌入 {data!r}，提取 {check.payload!r}"
        )

    return EmbedResult(
        text=out_source,
        sites=tuple(site_records),
        capacity_bits=capacity,
        used_bits=capacity,
        frame_bits=frame_len,
        copies_embedded=capacity / frame_len,
        payload_bytes=data,
    )


def analyze_code(
    source: str,
    *,
    codebook: CodeCodebook | None = None,
) -> CapacityReport:
    """容量与位点报告（不修改源码，与 seed 无关）。"""
    cb = codebook if codebook is not None else default_code_codebook()
    sites = enumerate_code_sites(source, cb, strict=True)
    capacity = sum(s.bits_per_site for s in sites)
    return CapacityReport(
        capacity_bits=capacity,
        max_payload_bytes=min(255, capacity // 8 - FRAME_OVERHEAD_BYTES),
        sites=tuple(_occurrence_records(sites)),
    )


def _occurrence_records(sites: list[CodeSite]) -> list[Site]:
    """逻辑位点 → 出现处级 Site 记录（span 排序，供 CLI/Web 高亮）。"""
    records = [
        Site(
            group_id=s.keyed_group_id,
            original=s.word,
            chosen=s.word,
            span_in=(start, end),
            span_out=(start, end),
            bits=None,
        )
        for s in sites
        for start, end in s.spans
    ]
    records.sort(key=lambda r: r.span_in[0])
    return records
