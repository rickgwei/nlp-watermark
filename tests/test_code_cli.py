"""nlp-watermark code 子命令测试。"""

import json

from nlp_watermark.cli import main
from tests.conftest import code_corpus


def run(argv, capsys):
    code = main(argv)
    out = capsys.readouterr().out
    return code, out


def test_cli_roundtrip_json(tmp_path, capsys, warm_code):
    src_file = tmp_path / "app.py"
    src_file.write_text(code_corpus(8), encoding="utf-8")

    code, out = run(
        ["code", "embed", "-p", "team:42", "-i", str(src_file), "--json"], capsys
    )
    assert code == 0
    embedded = json.loads(out)
    assert embedded["ok"] is True
    assert embedded["used_bits"] == embedded["capacity_bits"]

    marked = tmp_path / "marked.py"
    marked.write_text(embedded["text"], encoding="utf-8")
    code, out = run(["code", "extract", "-i", str(marked), "--json"], capsys)
    assert code == 0
    extracted = json.loads(out)
    assert extracted["payload"] == "team:42"
    assert extracted["agreement"] == 1.0


def test_cli_embed_output_file(tmp_path, capsys, warm_code):
    src_file = tmp_path / "app.py"
    src_file.write_text(code_corpus(6), encoding="utf-8")
    out_file = tmp_path / "out.py"
    code = main(
        ["code", "embed", "-p", "7", "-i", str(src_file), "-o", str(out_file),
         "--seed", "s9"]
    )
    assert code == 0
    captured = capsys.readouterr()  # 人类可读统计走 stderr，stdout 应为空
    assert captured.out == ""
    assert "已嵌入" in captured.err

    code, out = run(
        ["code", "extract", "-i", str(out_file), "--seed", "s9", "--json"], capsys
    )
    assert json.loads(out)["payload"] == "7"


def test_cli_capacity_exit_2(tmp_path, capsys, warm_code):
    src_file = tmp_path / "tiny.py"
    src_file.write_text("idx = 1\n", encoding="utf-8")
    code, out = run(
        ["code", "embed", "-p", "way-too-long", "-i", str(src_file), "--json"], capsys
    )
    assert code == 2
    assert json.loads(out)["error"]["code"] == "capacity"


def test_cli_source_parse_exit_2(tmp_path, capsys, warm_code):
    src_file = tmp_path / "broken.py"
    src_file.write_text('s = """未终结\n', encoding="utf-8")
    code, out = run(
        ["code", "embed", "-p", "x", "-i", str(src_file), "--json"], capsys
    )
    assert code == 2
    assert json.loads(out)["error"]["code"] == "source_parse"


def test_cli_extract_clean_exit_3(tmp_path, capsys, warm_code):
    src_file = tmp_path / "clean.py"
    src_file.write_text(code_corpus(2), encoding="utf-8")
    code, out = run(["code", "extract", "-i", str(src_file), "--json"], capsys)
    assert code == 3
    assert json.loads(out)["ok"] is False


def test_cli_analyze(tmp_path, capsys, warm_code):
    src_file = tmp_path / "app.py"
    src_file.write_text(code_corpus(1), encoding="utf-8")
    code, out = run(["code", "analyze", "-i", str(src_file), "--json"], capsys)
    assert code == 0
    report = json.loads(out)
    assert report["capacity_bits"] > 0
    kinds = {s["group_id"].split(":", 1)[0] for s in report["sites"]}
    assert kinds == {"id", "en", "zh"}


def test_cli_analyze_human(tmp_path, capsys, warm_code):
    src_file = tmp_path / "app.py"
    src_file.write_text("idx = 1\n# init the buffer 确实好用\n", encoding="utf-8")
    code, out = run(["code", "analyze", "-i", str(src_file)], capsys)
    assert code == 0
    assert "idx|index" in out
    assert "init|initialize" in out
