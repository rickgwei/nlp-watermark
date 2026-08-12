"""bit 帧编解码（纯函数，无第三方依赖）。

frame := LEN(8bit, 载荷字节数 0..255) ‖ PAYLOAD(UTF-8 bytes) ‖ CRC-8/SMBus
CRC-8/SMBus: poly=0x07, init=0x00, refin=false, refout=false, xorout=0x00,
覆盖 LEN 字节 + PAYLOAD 全部字节。
bit 序：字节按流顺序，字节内 MSB-first。
"""

from __future__ import annotations

from collections.abc import Sequence

from .errors import PayloadTooLargeError

MAX_PAYLOAD_BYTES = 255
FRAME_OVERHEAD_BYTES = 2  # LEN + CRC
MIN_FRAME_BITS = FRAME_OVERHEAD_BYTES * 8  # 空载荷帧长


class FrameTruncated(Exception):
    """bit 流长度不足以容纳 LEN 声明的完整帧。"""


class FrameCRCMismatch(Exception):
    """CRC 校验失败。"""


def frame_bits_len(payload_len: int) -> int:
    """载荷 payload_len 字节对应的帧长（bit）。"""
    return (payload_len + FRAME_OVERHEAD_BYTES) * 8


def crc8(data: bytes) -> int:
    """CRC-8/SMBus。"""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def bytes_to_bits(data: bytes) -> list[int]:
    """字节串 → bit 列表，字节内 MSB-first。"""
    return [(byte >> (7 - i)) & 1 for byte in data for i in range(8)]


def bits_to_bytes(bits: Sequence[int]) -> bytes:
    """bit 列表 → 字节串。len(bits) 必须是 8 的倍数。"""
    if len(bits) % 8:
        raise ValueError(f"bit 数 {len(bits)} 不是 8 的倍数")
    out = bytearray()
    for i in range(0, len(bits), 8):
        byte = 0
        for b in bits[i:i + 8]:
            byte = (byte << 1) | (b & 1)
        out.append(byte)
    return bytes(out)


def encode_frame(payload: bytes) -> list[int]:
    """载荷 → 帧 bit 流（未白化）。"""
    if len(payload) > MAX_PAYLOAD_BYTES:
        raise PayloadTooLargeError(len(payload))
    body = bytes([len(payload)]) + payload
    return bytes_to_bits(body + bytes([crc8(body)]))


def decode_frame(bits: Sequence[int]) -> bytes:
    """帧 bit 流（未白化，从帧首开始）→ 载荷。

    多余的尾部 bit 被忽略。截断抛 FrameTruncated，校验失败抛 FrameCRCMismatch。
    """
    if len(bits) < 8:
        raise FrameTruncated(f"仅 {len(bits)} bit，不足以读出长度头")
    payload_len = int(bits_to_bytes(bits[:8])[0])
    total = frame_bits_len(payload_len)
    if len(bits) < total:
        raise FrameTruncated(f"长度头声明帧长 {total} bit，仅有 {len(bits)} bit")
    frame = bits_to_bytes(bits[:total])
    body, crc = frame[:-1], frame[-1]
    if crc8(body) != crc:
        raise FrameCRCMismatch("CRC 校验失败")
    return body[1:]
