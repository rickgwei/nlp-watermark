# Changelog

[简体中文](CHANGELOG.md) | **English**

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-08-13

### Added

- Chinese text watermarking via semantic-preserving synonym substitution
  (jieba-based), with `embed` / `extract` / `analyze` APIs.
- Python source watermarking via identifier-group renaming and comment synonym
  rewriting, with `embed_code` / `extract_code` / `analyze_code` APIs.
- Blind extraction with fragment recovery: phase search, modular folding, and
  majority vote, plus confidence metrics (copies, bit agreement, false-positive
  estimate).
- Length-header + CRC-8 framing for payloads up to 255 bytes.
- HMAC-SHA256 seed keying: the seed permutes word→bit mappings and whitens the
  frame bit stream.
- Mandatory embed-time self-check: every embed re-extracts its own output and
  compares before returning.
- `nlp-watermark` CLI with `analyze`, `embed`, `extract`, `codebook`, `demo`,
  and `code {analyze,embed,extract}` subcommands; `--json` structured output.
- Local web demo (`nlp-watermark demo`), served on 127.0.0.1 only.
- Bundled validated codebooks: 50 Chinese synonym groups, 30 identifier groups,
  and 30 English comment-word groups.

[Unreleased]: https://github.com/rickgwei/nlp-watermark/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/rickgwei/nlp-watermark/releases/tag/v0.1.0
