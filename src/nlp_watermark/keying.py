"""seed 密钥调度（基于 HMAC-SHA256 的 PRF，无第三方依赖）。

seed 的两个作用点：
1. 组内 bit 映射置换：每组「词 → bit 值」= 规范索引 XOR mask，
   mask = PRF(seed, "map", group_id)。只依赖 group_id、与位点位置无关，
   这是碎片提取可行的前提。
2. 帧白化：发射 bit = frame[i] XOR keystream[i]，密钥流按帧内相对位置生成。
   错误 seed → 去白化后 LEN/CRC 全错 → 提取失败，seed 即密钥。
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Sequence

DEFAULT_SEED = "nlp-watermark-default"

_BLOCK_BITS = 256  # 每个 HMAC-SHA256 输出块提供的密钥流 bit 数


class KeySchedule:
    """由 seed 派生的确定性密钥调度。同 seed 必产生相同输出。"""

    def __init__(self, seed: str = DEFAULT_SEED):
        self.seed = seed
        self._key = seed.encode("utf-8")
        self._ks_cache: list[int] = []

    def _prf(self, label: bytes) -> bytes:
        return hmac.new(self._key, label, hashlib.sha256).digest()

    def group_mask(self, group_id: str, bits_per_site: int) -> int:
        """组 group_id 的映射置换掩码（0 .. 2^bits_per_site - 1）。"""
        digest = self._prf(b"map:" + group_id.encode("utf-8"))
        return digest[0] & ((1 << bits_per_site) - 1)

    def keystream(self, n: int) -> list[int]:
        """白化密钥流的前 n 个 bit（按帧内相对位置索引）。"""
        while len(self._ks_cache) < n:
            counter = len(self._ks_cache) // _BLOCK_BITS
            block = self._prf(b"whiten:" + str(counter).encode("ascii"))
            self._ks_cache.extend(
                (byte >> (7 - i)) & 1 for byte in block for i in range(8)
            )
        return self._ks_cache[:n]

    def whiten(self, bits: Sequence[int], offset: int = 0) -> list[int]:
        """XOR 白化/去白化（自逆）。offset 为首个 bit 的帧内相对位置。"""
        ks = self.keystream(offset + len(bits))
        return [b ^ ks[offset + i] for i, b in enumerate(bits)]

    def whiten_bit(self, bit: int, position: int) -> int:
        """单 bit 白化/去白化，position 为帧内相对位置。"""
        return bit ^ self.keystream(position + 1)[position]
