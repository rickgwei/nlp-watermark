from nlp_watermark.keying import DEFAULT_SEED, KeySchedule


def test_prf_deterministic():
    a, b = KeySchedule("seed-1"), KeySchedule("seed-1")
    assert a.group_mask("adv-queshi", 1) == b.group_mask("adv-queshi", 1)
    assert a.whiten([1, 0, 1, 1, 0]) == b.whiten([1, 0, 1, 1, 0])


def test_group_mask_range():
    ks = KeySchedule("any")
    for bits in (1, 2, 3):
        for gid in ("g1", "g2", "clf-long-ti"):
            assert 0 <= ks.group_mask(gid, bits) < (1 << bits)


def test_different_seeds_diverge():
    a, b = KeySchedule("scene-A"), KeySchedule("scene-B")
    masks_a = [a.group_mask(f"g{i}", 1) for i in range(64)]
    masks_b = [b.group_mask(f"g{i}", 1) for i in range(64)]
    assert masks_a != masks_b
    bits = [0] * 512
    assert a.whiten(bits) != b.whiten(bits)


def test_whiten_involutive():
    ks = KeySchedule(DEFAULT_SEED)
    bits = [1, 0, 1, 1, 0, 0, 1, 0] * 40
    assert ks.whiten(ks.whiten(bits)) == bits
    # 带 offset 同样自逆
    assert ks.whiten(ks.whiten(bits, offset=13), offset=13) == bits


def test_whiten_offset_consistency():
    # 整段白化 与 按位/分段白化 结果一致（帧内相对位置对齐）
    ks = KeySchedule("k")
    bits = [1, 0, 0, 1, 1, 1, 0, 1, 0, 1] * 60  # 跨越 256-bit 块边界
    whole = ks.whiten(bits)
    assert whole == ks.whiten(bits[:100]) + ks.whiten(bits[100:], offset=100)
    assert whole == [ks.whiten_bit(b, i) for i, b in enumerate(bits)]


def test_keystream_nontrivial():
    ks = KeySchedule("k")
    zeros = [0] * 512
    stream = ks.whiten(zeros)
    assert 0 < sum(stream) < 512  # 不是全 0 / 全 1
