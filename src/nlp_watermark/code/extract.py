"""代码水印盲提取：与文本场景共用 recover（对齐搜索 + 折叠 + 投票）。

词法容错（strict=False）：残缺片段也尽力收集出错前的 token。注意
标识符位点依赖全文件视角（独占存在判定），片段视角下 id 位点集合可能
与完整文件不同 ⇒ 片段恢复能力弱于文本场景；en/zh 注释位点则稳健。
"""

from __future__ import annotations

from ..errors import ExtractionError
from ..keying import DEFAULT_SEED, KeySchedule
from ..recover import recover_frame
from ..results import ExtractResult, Site
from .codebook import CodeCodebook, default_code_codebook
from .engine import enumerate_code_sites


def extract_code(
    source: str,
    *,
    seed: str = DEFAULT_SEED,
    codebook: CodeCodebook | None = None,
) -> ExtractResult:
    """从带水印 Python 源码（或其片段）盲提取载荷。失败抛 ExtractionError。"""
    cb = codebook if codebook is not None else default_code_codebook()
    ks = KeySchedule(seed)

    sites = enumerate_code_sites(source, cb, strict=False)
    if not sites:
        raise ExtractionError("no_sites", "源码中没有任何可用载体位点")

    bits: list[int] = []
    site_records: list[Site] = []
    for s in sites:
        k = s.bits_per_site
        value = s.canonical_index ^ ks.group_mask(s.keyed_group_id, k)
        bit_str = format(value, f"0{k}b")
        bits.extend(int(c) for c in bit_str)
        for start, end in s.spans:
            site_records.append(
                Site(
                    group_id=s.keyed_group_id,
                    original=s.word,
                    chosen=s.word,
                    span_in=(start, end),
                    span_out=(start, end),
                    bits=bit_str,
                )
            )
    site_records.sort(key=lambda r: r.span_in[0])

    rec = recover_frame(bits, ks, sites_found=len(sites))
    return ExtractResult(
        payload=rec.payload,
        payload_text=rec.payload.decode("utf-8"),
        sites_read=tuple(site_records),
        frame_bits=rec.frame_bits,
        copies=rec.copies,
        coverage=1.0,
        agreement=rec.agreement,
        fp_estimate=rec.fp_estimate,
        confidence=rec.confidence,
    )
