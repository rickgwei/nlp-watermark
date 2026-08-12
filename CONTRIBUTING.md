# 参与贡献

**简体中文** | [English](CONTRIBUTING.en.md)

感谢你的关注！欢迎提 issue 和 pull request。

## 开发环境

```bash
git clone https://github.com/rickgwei/nlp-watermark.git
cd nlp-watermark
uv sync
```

[uv](https://docs.astral.sh/uv/) 会自动准备好 Python 3.14。CLI 用
`uv run nlp-watermark …` 运行，本地演示页用 `uv run nlp-watermark demo` 启动。

## 测试

```bash
uv run pytest
```

测试套件（约 150 个用例）覆盖往返、碎片恢复、fuzz 与跨进程对称性——其中
少数用例会启动全新的 Python 子进程，首次运行时 jieba 构建词典缓存会稍慢。
提交 PR 前必须全部通过。

## 修改码本

中文码本由人工筛选维护，正确性依赖于它。提议增删词组前请：

1. 先读[码本筛选纪律](docs/codebook-guidelines.md)——收词标准与已排除词的
   记录都在里面。
2. 发 PR 之前先开一个 issue 说明想加/删的词组。
3. PR 中运行 `uv run nlp-watermark codebook validate` 并跑完整测试套件。

## Pull Request

- 改动保持小而聚焦。
- 项目不强制 formatter——与周边代码风格保持一致即可。
- docstring 与 CLI 提示信息使用中文是有意为之，请与现有文案保持一致。

在项目的一切交流场合请保持友善与建设性。
