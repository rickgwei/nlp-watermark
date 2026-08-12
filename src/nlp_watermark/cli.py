"""nlp-watermark 命令行工具。

子命令：embed / extract / analyze / codebook / demo，以及代码场景的
code embed / code extract / code analyze。
输入缺省 stdin，embed 输出缺省 stdout（人类可读统计走 stderr，方便管道
`nlp-watermark embed | nlp-watermark extract`）。--json 输出结构化结果。

退出码：0 成功；2 容量不足/载荷超限/源码无法解析；3 提取失败；
4 码本无效；1 其他错误。
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from pathlib import Path

from . import __name__ as _pkg  # noqa: F401  (保持包相对导入语义清晰)
from .code import (
    CodeCodebook,
    analyze_code,
    default_code_codebook,
    embed_code,
    extract_code,
)
from .codebook import Codebook, default_codebook
from .embed import analyze, embed
from .errors import (
    CapacityError,
    CodebookError,
    ExtractionError,
    PayloadTooLargeError,
    SourceParseError,
    NlpWatermarkError,
)
from .extract import extract
from .keying import DEFAULT_SEED
from .results import Site


def _read_input(path: str | None) -> str:
    if path:
        return Path(path).read_text(encoding="utf-8")
    return sys.stdin.read()


def _load_codebook(path: str | None) -> Codebook:
    return Codebook.load(path) if path else default_codebook()


def _load_code_codebook(args) -> CodeCodebook:
    """--codebook 指代码码本，--zh-codebook 覆盖注释中文码本。"""
    zh = Codebook.load(args.zh_codebook) if args.zh_codebook else None
    if args.codebook:
        return CodeCodebook.load(args.codebook, zh=zh)
    return default_code_codebook(zh=zh)


def _site_dict(s: Site) -> dict:
    return dataclasses.asdict(s)


def _emit_json(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False))


def _error_json(code: str, message: str, **extra) -> dict:
    return {"ok": False, "error": {"code": code, "message": message, **extra}}


def _handle_error(e: NlpWatermarkError, as_json: bool) -> int:
    if isinstance(e, (CapacityError,)):
        payload = _error_json(
            "capacity", str(e), needed_bits=e.needed_bits,
            available_bits=e.available_bits,
        )
        code = 2
    elif isinstance(e, PayloadTooLargeError):
        payload = _error_json("payload_too_large", str(e), size=e.size)
        code = 2
    elif isinstance(e, SourceParseError):
        payload = _error_json("source_parse", str(e))
        code = 2
    elif isinstance(e, ExtractionError):
        payload = _error_json(
            e.reason, str(e), sites_found=e.sites_found, bits_found=e.bits_found
        )
        code = 3
    elif isinstance(e, CodebookError):
        payload = _error_json("codebook", str(e), violations=e.violations)
        code = 4
    else:
        payload = _error_json("error", str(e))
        code = 1
    if as_json:
        _emit_json(payload)
    else:
        print(f"错误：{e}", file=sys.stderr)
    return code


def _cmd_embed(args) -> int:
    try:
        text = _read_input(args.input)
        result = embed(
            text, args.payload, seed=args.seed, codebook=_load_codebook(args.codebook)
        )
    except NlpWatermarkError as e:
        return _handle_error(e, args.json)
    if args.json:
        _emit_json(
            {
                "ok": True,
                "text": result.text,
                "capacity_bits": result.capacity_bits,
                "used_bits": result.used_bits,
                "frame_bits": result.frame_bits,
                "copies_embedded": round(result.copies_embedded, 3),
                "payload_len": len(result.payload_bytes),
                "sites": [_site_dict(s) for s in result.sites],
            }
        )
        return 0
    if args.output:
        Path(args.output).write_text(result.text, encoding="utf-8")
    else:
        print(result.text, end="" if result.text.endswith("\n") else "\n")
    changed = sum(1 for s in result.sites if s.original != s.chosen)
    print(
        f"已嵌入 {len(result.payload_bytes)} 字节载荷："
        f"容量 {result.capacity_bits} bit，帧长 {result.frame_bits} bit，"
        f"约 {result.copies_embedded:.2f} 个副本，"
        f"改动 {changed}/{len(result.sites)} 个位点",
        file=sys.stderr,
    )
    return 0


def _cmd_extract(args) -> int:
    try:
        text = _read_input(args.input)
        result = extract(
            text, seed=args.seed, codebook=_load_codebook(args.codebook)
        )
    except NlpWatermarkError as e:
        return _handle_error(e, args.json)
    if args.json:
        _emit_json(
            {
                "ok": True,
                "payload": result.payload_text,
                "frame_bits": result.frame_bits,
                "copies": round(result.copies, 3),
                "coverage": result.coverage,
                "agreement": round(result.agreement, 4),
                "fp_estimate": result.fp_estimate,
                "confidence": result.confidence,
                "sites_read": [_site_dict(s) for s in result.sites_read],
            }
        )
        return 0
    print(result.payload_text)
    print(
        f"置信度：{result.confidence}（副本 {result.copies:.2f}，"
        f"一致率 {result.agreement:.1%}，误报概率约 {result.fp_estimate:.2e}，"
        f"读取位点 {len(result.sites_read)} 个）",
        file=sys.stderr,
    )
    return 0


def _cmd_analyze(args) -> int:
    try:
        text = _read_input(args.input)
        report = analyze(text, codebook=_load_codebook(args.codebook))
    except NlpWatermarkError as e:
        return _handle_error(e, args.json)
    if args.json:
        _emit_json(
            {
                "ok": True,
                "capacity_bits": report.capacity_bits,
                "max_payload_bytes": report.max_payload_bytes,
                "sites": [_site_dict(s) for s in report.sites],
            }
        )
        return 0
    print(
        f"容量 {report.capacity_bits} bit，"
        f"最大载荷 {max(report.max_payload_bytes, 0)} 字节"
        + ("（不足以嵌入任何载荷）" if report.max_payload_bytes < 0 else "")
    )
    cb = _load_codebook(args.codebook)
    groups = {g.id: g for g in cb.groups}
    for s in report.sites:
        variants = "|".join(groups[s.group_id].words)
        print(f"  [{variants}] 当前 {s.original} @ {s.span_in[0]}-{s.span_in[1]} ({s.group_id})")
    return 0


def _cmd_code_embed(args) -> int:
    try:
        source = _read_input(args.input)
        result = embed_code(
            source, args.payload, seed=args.seed,
            codebook=_load_code_codebook(args),
        )
    except NlpWatermarkError as e:
        return _handle_error(e, args.json)
    if args.json:
        _emit_json(
            {
                "ok": True,
                "text": result.text,
                "capacity_bits": result.capacity_bits,
                "used_bits": result.used_bits,
                "frame_bits": result.frame_bits,
                "copies_embedded": round(result.copies_embedded, 3),
                "payload_len": len(result.payload_bytes),
                "sites": [_site_dict(s) for s in result.sites],
            }
        )
        return 0
    if args.output:
        Path(args.output).write_text(result.text, encoding="utf-8")
    else:
        print(result.text, end="" if result.text.endswith("\n") else "\n")
    changed = sum(1 for s in result.sites if s.original != s.chosen)
    print(
        f"已嵌入 {len(result.payload_bytes)} 字节载荷："
        f"容量 {result.capacity_bits} bit，帧长 {result.frame_bits} bit，"
        f"约 {result.copies_embedded:.2f} 个副本，"
        f"改动 {changed}/{len(result.sites)} 处出现点",
        file=sys.stderr,
    )
    return 0


def _cmd_code_extract(args) -> int:
    try:
        source = _read_input(args.input)
        result = extract_code(
            source, seed=args.seed, codebook=_load_code_codebook(args)
        )
    except NlpWatermarkError as e:
        return _handle_error(e, args.json)
    if args.json:
        _emit_json(
            {
                "ok": True,
                "payload": result.payload_text,
                "frame_bits": result.frame_bits,
                "copies": round(result.copies, 3),
                "coverage": result.coverage,
                "agreement": round(result.agreement, 4),
                "fp_estimate": result.fp_estimate,
                "confidence": result.confidence,
                "sites_read": [_site_dict(s) for s in result.sites_read],
            }
        )
        return 0
    print(result.payload_text)
    print(
        f"置信度：{result.confidence}（副本 {result.copies:.2f}，"
        f"一致率 {result.agreement:.1%}，误报概率约 {result.fp_estimate:.2e}，"
        f"读取出现点 {len(result.sites_read)} 个）",
        file=sys.stderr,
    )
    return 0


def _cmd_code_analyze(args) -> int:
    try:
        source = _read_input(args.input)
        cb = _load_code_codebook(args)
        report = analyze_code(source, codebook=cb)
    except NlpWatermarkError as e:
        return _handle_error(e, args.json)
    if args.json:
        _emit_json(
            {
                "ok": True,
                "capacity_bits": report.capacity_bits,
                "max_payload_bytes": report.max_payload_bytes,
                "sites": [_site_dict(s) for s in report.sites],
            }
        )
        return 0
    print(
        f"容量 {report.capacity_bits} bit，"
        f"最大载荷 {max(report.max_payload_bytes, 0)} 字节"
        + ("（不足以嵌入任何载荷）" if report.max_payload_bytes < 0 else "")
    )
    groups = {f"id:{g.id}": g for g in cb.identifier_groups}
    groups |= {f"en:{g.id}": g for g in cb.comment_en_groups}
    groups |= {f"zh:{g.id}": g for g in cb.zh.groups}
    for s in report.sites:
        variants = "|".join(groups[s.group_id].words)
        print(f"  [{variants}] 当前 {s.original} @ {s.span_in[0]}-{s.span_in[1]} ({s.group_id})")
    return 0


def _cmd_codebook(args) -> int:
    try:
        cb = _load_codebook(args.path)
    except CodebookError as e:
        return _handle_error(e, args.json)
    if args.action == "validate":
        if args.json:
            _emit_json({"ok": True, "name": cb.name, "sha256": cb.sha256})
        else:
            print(f"码本有效：{cb.name} v{cb.version}（{len(cb.groups)} 组）")
        return 0
    # info
    import jieba

    n_words = len(cb.all_words)
    info = {
        "ok": True,
        "name": cb.name,
        "version": cb.version,
        "groups": len(cb.groups),
        "words": n_words,
        "guard_words": len(cb.guard_words),
        "sha256": cb.sha256,
        "jieba_version": jieba.__version__,
    }
    if args.json:
        _emit_json(info)
    else:
        print(
            f"码本 {cb.name} v{cb.version}：{len(cb.groups)} 组 / {n_words} 词 / "
            f"{len(cb.guard_words)} 个 guard 词\n"
            f"sha256: {cb.sha256}\njieba: {jieba.__version__}"
        )
    return 0


def _cmd_demo(args) -> int:
    from .webdemo import serve

    serve(port=args.port)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="nlp-watermark", description="语义保持型文本/代码水印工具"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p, needs_seed=True):
        p.add_argument("-i", "--input", help="输入文件（缺省 stdin）")
        p.add_argument("--codebook", help="自定义码本 JSON 路径")
        p.add_argument("--json", action="store_true", help="输出 JSON")
        if needs_seed:
            p.add_argument(
                "--seed", default=DEFAULT_SEED,
                help=f"水印密钥（缺省 {DEFAULT_SEED!r}）",
            )

    p_embed = sub.add_parser("embed", help="嵌入水印")
    p_embed.add_argument("-p", "--payload", required=True, help="水印载荷文本")
    p_embed.add_argument("-o", "--output", help="输出文件（缺省 stdout）")
    add_common(p_embed)
    p_embed.set_defaults(func=_cmd_embed)

    p_extract = sub.add_parser("extract", help="提取水印（支持片段）")
    add_common(p_extract)
    p_extract.set_defaults(func=_cmd_extract)

    p_analyze = sub.add_parser("analyze", help="容量与位点报告")
    add_common(p_analyze, needs_seed=False)
    p_analyze.set_defaults(func=_cmd_analyze)

    p_code = sub.add_parser("code", help="Python 源码水印（标识符/注释同义替换）")
    code_sub = p_code.add_subparsers(dest="code_command", required=True)

    def add_code_common(p, needs_seed=True):
        add_common(p, needs_seed=needs_seed)
        p.add_argument("--zh-codebook", help="注释中文码本 JSON 路径（缺省内置）")

    pc_embed = code_sub.add_parser("embed", help="嵌入水印到 Python 源码")
    pc_embed.add_argument("-p", "--payload", required=True, help="水印载荷文本")
    pc_embed.add_argument("-o", "--output", help="输出文件（缺省 stdout）")
    add_code_common(pc_embed)
    pc_embed.set_defaults(func=_cmd_code_embed)

    pc_extract = code_sub.add_parser("extract", help="从源码提取水印（支持片段）")
    add_code_common(pc_extract)
    pc_extract.set_defaults(func=_cmd_code_extract)

    pc_analyze = code_sub.add_parser("analyze", help="源码容量与位点报告")
    add_code_common(pc_analyze, needs_seed=False)
    pc_analyze.set_defaults(func=_cmd_code_analyze)

    p_cb = sub.add_parser("codebook", help="码本工具")
    p_cb.add_argument("action", choices=["validate", "info"])
    p_cb.add_argument("path", nargs="?", help="码本 JSON 路径（缺省内置码本）")
    p_cb.add_argument("--json", action="store_true")
    p_cb.set_defaults(func=_cmd_codebook)

    p_demo = sub.add_parser("demo", help="启动本地 Web 演示页")
    p_demo.add_argument("--port", type=int, default=8765)
    p_demo.set_defaults(func=_cmd_demo)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
