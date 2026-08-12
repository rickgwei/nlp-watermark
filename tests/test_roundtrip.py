import random
import subprocess
import sys

import pytest

import nlp_watermark
from tests.conftest import corpus


@pytest.mark.parametrize("payload", ["", "A", "你好水印", "🔒id:42"],
                         ids=["empty", "ascii", "chinese", "emoji-mixed"])
@pytest.mark.parametrize("seed", ["nlp-watermark-default", "prod-2026"])
def test_roundtrip_matrix(warm_session, payload, seed):
    text = corpus(4)  # "你好水印" 帧长 112 bit，需要 4 份语料的容量
    r = nlp_watermark.embed(text, payload, seed=seed)
    e = nlp_watermark.extract(r.text, seed=seed)
    assert e.payload_text == payload
    assert e.agreement == 1.0
    assert e.coverage == 1.0
    assert e.copies == pytest.approx(r.copies_embedded)


def test_embed_result_fields(warm_session):
    text = corpus(2)
    r = nlp_watermark.embed(text, "42")
    assert r.payload_bytes == b"42"
    assert r.frame_bits == (2 + 2) * 8
    assert r.capacity_bits == len(r.sites) >= r.frame_bits  # 全部 1-bit 组
    assert r.copies_embedded == r.capacity_bits / r.frame_bits
    # span 一致性：span_out 处就是 chosen 词
    for s in r.sites:
        assert r.text[s.span_out[0]:s.span_out[1]] == s.chosen
        assert text[s.span_in[0]:s.span_in[1]] == s.original


def test_cyclic_repetition(warm_session):
    # 循环重复嵌入：位点 i 与 i+L 的发射 bit 相同（全 1-bit 组时）
    text = corpus(3)
    r = nlp_watermark.embed(text, "A")  # L = 24
    bits = [s.bits for s in r.sites]
    L = r.frame_bits
    for i in range(len(bits) - L):
        assert bits[i] == bits[i + L]


def test_unwatermarked_text_round(warm_session):
    # 嵌入后再嵌入不同载荷：以水印文本为输入重新嵌入，提取得到新载荷
    text = corpus(3)
    r1 = nlp_watermark.embed(text, "第一")
    r2 = nlp_watermark.embed(r1.text, "第二")
    assert nlp_watermark.extract(r2.text).payload_text == "第二"


def test_double_process_symmetry(tmp_path, warm_session):
    # 双进程对称性：冷启动的子进程提取，排除进程内共享状态作弊
    text = corpus(3)
    r = nlp_watermark.embed(text, "跨进程", seed="proc-seed")
    f = tmp_path / "wm.txt"
    f.write_text(r.text, encoding="utf-8")
    out = subprocess.run(
        [
            sys.executable,
            "-c",
            "import pathlib, sys; import nlp_watermark; "
            f"t = pathlib.Path({str(f)!r}).read_text(encoding='utf-8'); "
            "print(nlp_watermark.extract(t, seed='proc-seed').payload_text)",
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "跨进程"


FILLERS = [
    "他{}来了。",
    "这件事{}很难办。",
    "大家{}都同意了。",
    "天气{}冷了下来。",
    "我们{}把事情做完。",
    "她{}说不知道。",
    "结果{}是这样。",
]

PAYLOAD_POOL = ["", "x", "42", "你好", "水印🔒", "id:1234"]


def test_fuzz_roundtrip(warm_session):
    rng = random.Random(20260812)
    cb = nlp_watermark.default_codebook()
    words = cb.all_words
    for round_no in range(60):
        n = rng.randint(30, 80)
        parts = []
        for _ in range(n):
            parts.append(rng.choice(FILLERS).format(rng.choice(words)))
        text = "".join(parts)
        payload = rng.choice(PAYLOAD_POOL)
        seed = f"fuzz-{rng.randint(0, 999999)}"
        needed = (len(payload.encode("utf-8")) + 2) * 8
        if nlp_watermark.analyze(text).capacity_bits < needed:
            continue
        r = nlp_watermark.embed(text, payload, seed=seed)
        e = nlp_watermark.extract(r.text, seed=seed)
        assert e.payload_text == payload, f"round {round_no}: {text[:80]}"
        assert e.agreement == 1.0
