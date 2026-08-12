# 更新日志

**简体中文** | [English](CHANGELOG.en.md)

本项目所有重要变更都会记录在此文件中。

格式基于 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循[语义化版本](https://semver.org/lang/zh-CN/)。

## [Unreleased]

## [0.1.0] - 2026-08-13

### 新增

- 中文文本水印：基于 jieba 的语义保持型同义词替换，提供 `embed` / `extract` /
  `analyze` API。
- Python 源码水印：标识符同义组改名 + 注释同义词改写，提供 `embed_code` /
  `extract_code` / `analyze_code` API。
- 盲提取与碎片恢复：对齐搜索、模帧长折叠、多数投票，并输出置信度指标
  （副本数、bit 一致率、误报概率估计）。
- 长度头 + CRC-8 帧编码，载荷最长 255 字节。
- HMAC-SHA256 seed 密钥调度：seed 置换「词→bit」映射并对帧 bit 流白化。
- 强制嵌入自校验：每次嵌入后立即完整提取一遍比对，通过才返回。
- `nlp-watermark` CLI：`analyze`、`embed`、`extract`、`codebook`、`demo` 及
  `code {analyze,embed,extract}` 子命令；`--json` 结构化输出。
- 本地 Web 演示页（`nlp-watermark demo`），仅绑定 127.0.0.1。
- 内置经校验的码本：50 组中文同义词、30 组标识符、30 组英文注释词。

[Unreleased]: https://github.com/rickgwei/nlp-watermark/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/rickgwei/nlp-watermark/releases/tag/v0.1.0
