import json

from nlp_watermark.cli import main
from tests.conftest import corpus


def test_cli_embed_extract_json(tmp_path, capsys, warm_session):
    src = tmp_path / "in.txt"
    src.write_text(corpus(2), encoding="utf-8")
    rc = main(["embed", "-p", "42", "-i", str(src), "--json", "--seed", "s"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] and out["copies_embedded"] > 1
    assert len(out["sites"]) == out["capacity_bits"]

    wm = tmp_path / "wm.txt"
    wm.write_text(out["text"], encoding="utf-8")
    rc = main(["extract", "-i", str(wm), "--json", "--seed", "s"])
    out2 = json.loads(capsys.readouterr().out)
    assert rc == 0 and out2["payload"] == "42" and out2["confidence"] in "高中低"


def test_cli_capacity_exit_code(tmp_path, capsys, warm_session):
    src = tmp_path / "in.txt"
    src.write_text("今天天气确实不错。", encoding="utf-8")
    rc = main(["embed", "-p", "42", "-i", str(src), "--json"])
    assert rc == 2
    err = json.loads(capsys.readouterr().out)
    assert not err["ok"] and err["error"]["code"] == "capacity"
    assert err["error"]["needed_bits"] == 32


def test_cli_extract_failure_exit_code(tmp_path, capsys, warm_session):
    src = tmp_path / "in.txt"
    src.write_text(corpus(2), encoding="utf-8")
    rc = main(["extract", "-i", str(src), "--json"])
    assert rc == 3
    err = json.loads(capsys.readouterr().out)
    assert err["error"]["code"] in ("crc_mismatch", "insufficient_bits")


def test_cli_codebook_info(capsys):
    rc = main(["codebook", "info", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert rc == 0 and out["groups"] == 50 and out["jieba_version"] == "0.42.1"


def test_cli_analyze(tmp_path, capsys, warm_session):
    src = tmp_path / "in.txt"
    src.write_text(corpus(1), encoding="utf-8")
    rc = main(["analyze", "-i", str(src), "--json"])
    out = json.loads(capsys.readouterr().out)
    assert rc == 0 and out["capacity_bits"] == len(out["sites"]) > 30
