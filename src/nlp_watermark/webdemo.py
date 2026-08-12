"""本地 Web 演示服务（标准库 ThreadingHTTPServer，仅绑定 127.0.0.1）。

端点：
  GET  /            演示页
  GET  /api/info    码本与环境信息
  POST /api/embed   {text, payload, seed?, mode?}
  POST /api/extract {text, seed?, mode?}
  POST /api/analyze {text, mode?}
mode ∈ {"text", "code"}，缺省 "text"；"code" 走 Python 源码水印管线。
"""

from __future__ import annotations

import dataclasses
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources

from .code import analyze_code, default_code_codebook, embed_code, extract_code
from .codebook import default_codebook
from .embed import analyze, embed
from .errors import (
    CapacityError,
    ExtractionError,
    PayloadTooLargeError,
    SourceParseError,
    NlpWatermarkError,
)
from .extract import extract
from .keying import DEFAULT_SEED

_MAX_BODY = 1 << 20  # 1 MiB


def _error_payload(e: NlpWatermarkError) -> dict:
    if isinstance(e, CapacityError):
        return {
            "code": "capacity",
            "message": str(e),
            "needed_bits": e.needed_bits,
            "available_bits": e.available_bits,
        }
    if isinstance(e, PayloadTooLargeError):
        return {"code": "payload_too_large", "message": str(e), "size": e.size}
    if isinstance(e, SourceParseError):
        return {"code": "source_parse", "message": str(e)}
    if isinstance(e, ExtractionError):
        return {
            "code": e.reason,
            "message": str(e),
            "sites_found": e.sites_found,
            "bits_found": e.bits_found,
        }
    return {"code": "error", "message": str(e)}


class DemoHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # 安静模式
        pass

    def _send_json(self, obj: dict, status: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            html = (
                resources.files("nlp_watermark").joinpath("data/index.html").read_bytes()
            )
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return
        if self.path == "/api/info":
            import jieba

            cb = default_codebook()
            ccb = default_code_codebook()
            self._send_json(
                {
                    "ok": True,
                    "name": cb.name,
                    "version": cb.version,
                    "groups": len(cb.groups),
                    "words": len(cb.all_words),
                    "sha256": cb.sha256[:16],
                    "jieba_version": jieba.__version__,
                    "default_seed": DEFAULT_SEED,
                    "code_codebook": {
                        "name": ccb.name,
                        "version": ccb.version,
                        "identifier_groups": len(ccb.identifier_groups),
                        "comment_en_groups": len(ccb.comment_en_groups),
                        "sha256": ccb.sha256[:16],
                    },
                }
            )
            return
        self.send_error(404)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > _MAX_BODY:
            self._send_json(
                {"ok": False, "error": {"code": "bad_request",
                                        "message": "请求体缺失或过大"}},
                status=400,
            )
            return
        try:
            req = json.loads(self.rfile.read(length))
            text = req.get("text", "")
            seed = req.get("seed") or DEFAULT_SEED
            mode = req.get("mode") or "text"
        except (json.JSONDecodeError, AttributeError):
            self._send_json(
                {"ok": False, "error": {"code": "bad_request",
                                        "message": "JSON 解析失败"}},
                status=400,
            )
            return
        if mode not in ("text", "code"):
            self._send_json(
                {"ok": False, "error": {"code": "bad_request",
                                        "message": f"未知 mode：{mode!r}"}},
                status=400,
            )
            return
        do_embed = embed_code if mode == "code" else embed
        do_extract = extract_code if mode == "code" else extract
        do_analyze = analyze_code if mode == "code" else analyze

        try:
            if self.path == "/api/embed":
                r = do_embed(text, req.get("payload", ""), seed=seed)
                self._send_json(
                    {
                        "ok": True,
                        "text": r.text,
                        "capacity_bits": r.capacity_bits,
                        "frame_bits": r.frame_bits,
                        "copies_embedded": r.copies_embedded,
                        "sites": [dataclasses.asdict(s) for s in r.sites],
                    }
                )
            elif self.path == "/api/extract":
                r = do_extract(text, seed=seed)
                self._send_json(
                    {
                        "ok": True,
                        "payload": r.payload_text,
                        "frame_bits": r.frame_bits,
                        "copies": r.copies,
                        "coverage": r.coverage,
                        "agreement": r.agreement,
                        "fp_estimate": r.fp_estimate,
                        "confidence": r.confidence,
                        "sites_read": [dataclasses.asdict(s) for s in r.sites_read],
                    }
                )
            elif self.path == "/api/analyze":
                report = do_analyze(text)
                self._send_json(
                    {
                        "ok": True,
                        "capacity_bits": report.capacity_bits,
                        "max_payload_bytes": report.max_payload_bytes,
                        "sites": [dataclasses.asdict(s) for s in report.sites],
                    }
                )
            else:
                self.send_error(404)
        except NlpWatermarkError as e:
            self._send_json({"ok": False, "error": _error_payload(e)})


def serve(port: int = 8765) -> None:
    default_codebook()  # 预热码本与 jieba 词典
    default_code_codebook()  # 预热代码码本
    server = ThreadingHTTPServer(("127.0.0.1", port), DemoHandler)
    print(f"nlp-watermark 演示页：http://127.0.0.1:{port}/  （Ctrl+C 停止）")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
