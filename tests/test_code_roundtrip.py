"""代码水印端到端回环：嵌入→编译→执行等价→提取。"""

import random
import subprocess
import sys

import pytest

from nlp_watermark import DEFAULT_SEED, analyze_code, embed_code, extract_code
from nlp_watermark.errors import CapacityError
from tests.conftest import code_corpus

PAYLOADS = ["", "id:42", "团队甲", "审计🙂7"]
SEEDS = [DEFAULT_SEED, "k-2026"]


def run_pipeline(source):
    """执行源码并驱动其入口函数，返回全部可观察输出。"""
    ns = {}
    exec(compile(source, "<t>", "exec"), ns)
    push, buf = ns["make_pipeline"](4)
    pushes = [push(i * 3) for i in range(6)]
    res, msg = ns["summarize"]([1, 5, 2, 9, 4])
    return pushes, list(buf), res, msg


@pytest.mark.parametrize("seed", SEEDS, ids=["seed-default", "seed-custom"])
@pytest.mark.parametrize(
    "payload", PAYLOADS, ids=["empty", "ascii", "chinese", "emoji-mixed"]
)
def test_roundtrip_matrix(warm_code, payload, seed):
    src = code_corpus(8)
    r = embed_code(src, payload, seed=seed)
    assert r.payload_bytes == payload.encode("utf-8")
    assert r.used_bits == r.capacity_bits  # 循环重复：容量全部用满
    compile(r.text, "<wm>", "exec")  # 水印后必须仍是合法 Python
    ex = extract_code(r.text, seed=seed)
    assert ex.payload == payload.encode("utf-8")
    assert ex.agreement == 1.0
    assert ex.confidence in ("高", "中")


def test_exec_equivalence(warm_code):
    src = code_corpus(4)
    r = embed_code(src, "prov-9", seed="s-exec")
    assert run_pipeline(r.text) == run_pipeline(src)


def test_docstring_and_pragma_untouched(warm_code):
    src = "# type: ignore\n" + code_corpus(4)
    r = embed_code(src, "x", seed="s1")
    assert r.text.startswith("# type: ignore\n")
    assert '"""统计管道示例：读取记录、聚合计数、输出摘要。"""' in r.text


def test_reembed_overwrites(warm_code):
    src = code_corpus(8)
    first = embed_code(src, "old-1", seed="s1")
    second = embed_code(first.text, "new-2", seed="s1")
    assert extract_code(second.text, seed="s1").payload == b"new-2"


def test_capacity_error(warm_code):
    with pytest.raises(CapacityError) as ei:
        embed_code("idx = 1\n", "far-too-long-payload")
    assert ei.value.available_bits == 1


def test_analyze_matches_embed_capacity(warm_code):
    src = code_corpus(3)
    report = analyze_code(src)
    r = embed_code(src, "", seed="s1")
    assert report.capacity_bits == r.capacity_bits
    for s in report.sites:
        assert src[s.span_in[0]:s.span_in[1]] == s.original


def test_cold_start_subprocess(tmp_path, warm_code):
    """子进程冷启动提取：排除任何进程内缓存的对称性作弊。"""
    r = embed_code(code_corpus(4), "cold-7", seed="s1")
    marked = tmp_path / "marked.py"
    marked.write_text(r.text, encoding="utf-8")
    prog = (
        "from nlp_watermark import extract_code\n"
        f"src = open({str(marked)!r}, encoding='utf-8').read()\n"
        "print(extract_code(src, seed='s1').payload_text)\n"
    )
    out = subprocess.run(
        [sys.executable, "-c", prog], capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == "cold-7"


IDENT_WORDS = ["idx", "tmp", "cnt", "buf", "val", "res", "err", "num", "pos", "seq"]
COMMENT_POOL = [
    "# init the buffer before use\n",
    "# calc max and min of the batch\n",
    "# 我们之前来过一次，大约是上个月。\n",
    "# 如果依然失败，立刻重试。\n",
    "# sync config with the temp copy\n",
    "# recv the auth info and eval it\n",
]
PAYLOAD_POOL = ["", "a", "id:7", "组42", "k-🙂"]


def test_fuzz_roundtrip(warm_code):
    rng = random.Random(20260812)
    for _ in range(30):
        lines = []
        for w in rng.sample(IDENT_WORDS, rng.randint(2, 6)):
            lines.append(f"{w} = {rng.randint(0, 99)}\n")
        for _ in range(rng.randint(2, 10)):
            lines.append(rng.choice(COMMENT_POOL))
        rng.shuffle(lines)
        src = "".join(lines)
        payload = rng.choice(PAYLOAD_POOL)
        seed = rng.choice(["s1", "s2"])
        needed = (len(payload.encode("utf-8")) + 2) * 8
        if analyze_code(src).capacity_bits < needed:
            continue
        r = embed_code(src, payload, seed=seed)
        compile(r.text, "<fuzz>", "exec")
        assert extract_code(r.text, seed=seed).payload == payload.encode("utf-8")
