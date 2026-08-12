"""盲提取：完整文本与碎片统一走 recover（完整文本是 o=0 命中的特例）。"""

from __future__ import annotations

from .codebook import Codebook, default_codebook
from .engine import enumerate_sites
from .errors import ExtractionError
from .keying import DEFAULT_SEED, KeySchedule
from .recover import recover_frame
from .results import ExtractResult, Site
from .tokenizer import get_session


def extract(
    text: str,
    *,
    seed: str = DEFAULT_SEED,
    codebook: Codebook | None = None,
) -> ExtractResult:
    """从带水印文本（或其片段）盲提取载荷。失败抛 ExtractionError。"""
    cb = codebook if codebook is not None else default_codebook()
    session = get_session(cb)
    ks = KeySchedule(seed)

    sites = enumerate_sites(session, text)
    if not sites:
        raise ExtractionError("no_sites", "文本中没有任何可用载体位点")

    bits: list[int] = []
    site_records: list[Site] = []
    for s in sites:
        k = s.bits_per_site
        value = s.canonical_index ^ ks.group_mask(s.group.id, k)
        bit_str = format(value, f"0{k}b")
        bits.extend(int(c) for c in bit_str)
        site_records.append(
            Site(
                group_id=s.group.id,
                original=s.word,
                chosen=s.word,
                span_in=(s.start, s.end),
                span_out=(s.start, s.end),
                bits=bit_str,
            )
        )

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
