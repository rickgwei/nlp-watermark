# Contributing to nlp-watermark

[简体中文](CONTRIBUTING.md) | **English**

Thanks for your interest! Issues and pull requests are welcome.

## Development setup

```bash
git clone https://github.com/rickgwei/nlp-watermark.git
cd nlp-watermark
uv sync
```

[uv](https://docs.astral.sh/uv/) provisions Python 3.14 automatically. Run the
CLI with `uv run nlp-watermark …` and the local demo with
`uv run nlp-watermark demo`.

## Tests

```bash
uv run pytest
```

The suite (~150 tests) covers roundtrips, fragment recovery, fuzzing, and
cross-process symmetry — a few tests spawn fresh Python subprocesses, and the
first run is slower while jieba builds its dictionary cache. All tests must
pass before a PR.

## Codebook changes

The Chinese codebook is curated by hand and correctness depends on it. Before
proposing additions or removals:

1. Read the **codebook curation discipline** in
   [docs/codebook-guidelines.md](docs/codebook-guidelines.md) — the inclusion
   criteria and the list of known-rejected words are inherently about Chinese
   linguistics, so that document (in Chinese) is authoritative.
2. Open an issue describing the proposed groups before sending a PR.
3. In the PR, run `uv run nlp-watermark codebook validate` and the full test
   suite.

## Pull requests

- Keep changes small and focused.
- No formatter is enforced — match the style of the surrounding code.
- Docstrings and CLI messages are written in Chinese by design; please keep
  them consistent with the existing text.

Be kind and constructive in all project spaces.
