import pytest

from nlp_watermark.errors import PayloadTooLargeError
from nlp_watermark.framing import (
    FrameCRCMismatch,
    FrameTruncated,
    bits_to_bytes,
    bytes_to_bits,
    crc8,
    decode_frame,
    encode_frame,
    frame_bits_len,
)


def test_crc8_standard_check_value():
    # CRC-8/SMBus 的标准 check 值："123456789" -> 0xF4
    assert crc8(b"123456789") == 0xF4


def test_crc8_empty():
    assert crc8(b"") == 0x00


def test_bits_bytes_roundtrip():
    data = bytes(range(256))
    assert bits_to_bytes(bytes_to_bits(data)) == data


def test_bits_msb_first():
    assert bytes_to_bits(b"\x80") == [1, 0, 0, 0, 0, 0, 0, 0]
    assert bytes_to_bits(b"\x01") == [0, 0, 0, 0, 0, 0, 0, 1]


def test_bits_to_bytes_rejects_partial_byte():
    with pytest.raises(ValueError):
        bits_to_bytes([1, 0, 1])


@pytest.mark.parametrize(
    "payload",
    [b"", b"A", "水印🔒".encode("utf-8"), bytes(255)],
    ids=["empty", "one-byte", "utf8-emoji", "max-255"],
)
def test_frame_roundtrip(payload):
    bits = encode_frame(payload)
    assert len(bits) == frame_bits_len(len(payload))
    assert decode_frame(bits) == payload


def test_frame_trailing_bits_ignored():
    bits = encode_frame(b"hi") + [1, 0, 1, 1]
    assert decode_frame(bits) == b"hi"


def test_payload_too_large():
    with pytest.raises(PayloadTooLargeError):
        encode_frame(bytes(256))


def test_single_bit_flip_detected():
    payload = "测试".encode("utf-8")
    bits = encode_frame(payload)
    for i in range(len(bits)):
        corrupted = list(bits)
        corrupted[i] ^= 1
        # 翻转 LEN 位可能变成 FrameTruncated（声明帧长变大）或 CRC 失败，
        # 但绝不允许静默解出错误载荷。
        try:
            decoded = decode_frame(corrupted)
        except (FrameCRCMismatch, FrameTruncated):
            continue
        assert decoded != payload, f"bit {i} 翻转未被检出"


def test_truncated_stream():
    bits = encode_frame(b"hello")
    with pytest.raises(FrameTruncated):
        decode_frame(bits[:-1])
    with pytest.raises(FrameTruncated):
        decode_frame(bits[:5])
