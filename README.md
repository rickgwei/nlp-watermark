# nlp-watermark

**English** | [简体中文](README.zh-CN.md)

[![CI](https://github.com/rickgwei/nlp-watermark/actions/workflows/ci.yml/badge.svg)](https://github.com/rickgwei/nlp-watermark/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.14+](https://img.shields.io/badge/python-3.14%2B-blue.svg)](https://www.python.org/downloads/)

Semantic-preserving watermarks for **Chinese text** and **Python source code**.
`nlp-watermark` embeds a short payload (up to 255 bytes) into content without
changing its meaning, and recovers it later by **blind extraction** — no
original needed, even from a fragment of the marked content.

The trick: swapping 「一**笼**包子」 for 「一**屉**包子」 (both mean "a steamer
basket of buns") encodes one bit. So does renaming `idx` to `index` in Python
source, or rewriting `init` to `initialize` in a comment. With enough such
sites, a payload like `id:42` rides along invisibly and can be recovered from
the marked content alone — given the right seed.

```text
original:     早晨我打算去买一笼包子。
watermarked:  早晨我打算去买一屉包子。      # 笼 → 屉 carries one bit
```

## Showcase

Screenshots from the built-in web demo (`uv run nlp-watermark demo`; the UI is
in Chinese):

**Embedding `id:42` into Chinese text** — highlighted words are codebook
sites; dark marks were rewritten to carry their bit, light marks already
matched it:

![Embedding a payload into Chinese text in the web demo](docs/demo-embed.png)

**Blind extraction from a fragment** — the first and last sentences were cut
off, yet the payload comes back with high confidence, alongside the recovered
copies, bit agreement, and false-positive estimate:

![Extracting the payload from a text fragment](docs/demo-extract.png)

**Watermarking Python source** — identifiers are renamed within their synonym
groups (`buf`→`buffer`, `msg`→`message`) and comment words are rewritten
(`init`→`initialize`, `calc`→`calculate`), while the code's behavior is
unchanged:

![Embedding a payload into Python source](docs/demo-code.png)

## Features

- **Two carriers, one pipeline** — Chinese text (jieba-segmented synonym
  substitution) and Python source (identifier renaming + comment synonyms)
  share the same framing, keying, and recovery machinery.
- **Arbitrary short payloads** — any bytes up to 255, framed with a length
  header and CRC-8 checksum.
- **Blind extraction & fragment recovery** — no original text needed; a
  fragment of the marked content is enough (phase search + modular folding +
  majority vote), with confidence metrics: recovered copies, bit agreement,
  and a false-positive estimate.
- **Seed keying** — HMAC-SHA256-derived bit mappings and frame whitening; the
  wrong seed extracts nothing.
- **Mandatory self-check** — every embed immediately re-extracts its own
  output and compares, so the watermark it emits is guaranteed recoverable.
- **Small and dependency-light** — pure Python, one runtime dependency
  (jieba), ships `py.typed`.

## Requirements

- Python ≥ 3.14 ([uv](https://docs.astral.sh/uv/) recommended — it provisions
  Python for you)
- One runtime dependency: jieba, **pinned to 0.42.1**. The pin is
  load-bearing: site detection depends on exact segmentation behavior, so the
  embedder and extractor must run the identical jieba version (see
  [Version consistency](#version-consistency)).

## Installation

Clone and sync (recommended for trying it out and for development):

```bash
git clone https://github.com/rickgwei/nlp-watermark.git
cd nlp-watermark
uv sync
uv run nlp-watermark --help
```

Install the CLI as a standalone tool:

```bash
uv tool install git+https://github.com/rickgwei/nlp-watermark.git
```

Use as a library (requires Python ≥ 3.14; no PyPI release yet):

```bash
pip install git+https://github.com/rickgwei/nlp-watermark.git
```

## Quickstart

### CLI — text

```bash
# Analyze capacity (~1 bit per replaceable word; a payload needs (bytes+2)×8 bits)
uv run nlp-watermark analyze -i input.txt

# Embed (marked text → stdout, human-readable stats → stderr, pipe-friendly)
uv run nlp-watermark embed -p "id:42" --seed prod-2026 -i input.txt -o marked.txt

# Extract (full text or a fragment)
uv run nlp-watermark extract --seed prod-2026 -i marked.txt
```

### CLI — Python source

```bash
uv run nlp-watermark code analyze -i app.py
uv run nlp-watermark code embed -p "team:42" --seed prod-2026 -i app.py -o marked.py
uv run nlp-watermark code extract --seed prod-2026 -i marked.py
```

> **Note** — the CLI's human-readable messages (and the library docstrings)
> are currently written in Chinese. Add `--json` for language-neutral
> structured output; prefer it for scripting. See the
> [CLI reference](#cli-reference) for subcommands and exit codes.

### Web demo

```bash
uv run nlp-watermark demo --port 8765
```

Then open http://127.0.0.1:8765 — a self-contained page (bound to localhost
only) for interactively embedding and extracting in both text and code modes.

### Library

```python
import nlp_watermark

marked = nlp_watermark.embed(text, "id:42", seed="prod-2026")   # EmbedResult
result = nlp_watermark.extract(marked.text, seed="prod-2026")   # ExtractResult
result.payload_text   # "id:42"
result.confidence     # "高" / "中" / "低" (high / medium / low — see note)
result.copies, result.agreement, result.fp_estimate             # confidence metrics

nlp_watermark.analyze(text).capacity_bits                       # capacity report

# Python source
marked = nlp_watermark.embed_code(source, "team:42", seed="prod-2026")
result = nlp_watermark.extract_code(marked.text, seed="prod-2026")
```

Failures raise exceptions: `CapacityError` (reports the bit shortfall),
`ExtractionError` (`.reason` ∈ `no_sites` / `insufficient_bits` /
`crc_mismatch`), and friends.

> **Note** — `result.confidence` is one of the Chinese string literals
> `"高"` (high), `"中"` (medium), `"低"` (low). Compare against these exact
> strings.

## How it works

```text
embed:    text ─split─> Han blocks ─jieba─> tokens ─codebook─> site sequence
          payload ─[LEN ‖ UTF-8 ‖ CRC-8]─> frame ─seed whitening─> bits ─cyclic repeat─> variant per site
extract:  same site detection ─read variants─> bits ─phase search + mod-L fold + majority vote─> frame ─CRC/UTF-8─> payload
```

1. **Codebook** — 50 groups of semantically equivalent Chinese words
   (adverbs, conjunctions, measure words, …). The variant order inside a group
   is canonical: the variant's index is the bit value. Groups with collocation
   constraints (like 笼/屉) carry a context-guard whitelist and only form a
   site when the following word is safe: 「一笼**包子**」 qualifies, 「一笼鸟」
   is left untouched.
2. **Segmentation consistency** (the correctness core) — embedding and
   extraction call the *same* site-detection function. For each Han clause,
   every variant assignment is enumerated and re-segmented; if any assignment
   would change the segmentation, the whole clause is discarded untouched
   (all-or-nothing). Both sides therefore see identical site sequences, and
   every embed ends with a mandatory self-check.
3. **Fragment recovery** — the frame repeats cyclically across all sites. The
   extractor doesn't know the fragment's phase, so it tries each hypothetical
   start: read the length header, fold the fragment's bits modulo the frame
   length, majority-vote each position, then verify CRC-8 and UTF-8. Any
   fragment carrying at least one frame length of site bits can be recovered —
   no contiguous complete copy required. Local tampering is absorbed by the
   majority vote and honestly reflected in the agreement metric.
4. **Seed** — HMAC-SHA256 as a PRF. Each group's word→bit mapping is permuted
   by `PRF(seed, group_id)` (position-independent, hence fragment-friendly),
   and the frame bit stream is whitened by XOR with a seed-derived keystream.

### Python source carriers

Source is lexed with the stdlib `tokenize` module (zero extra dependencies);
three carrier kinds merge into a single bit stream:

- **id — identifier renaming**: one distinct identifier = one site; renaming
  rewrites *every* occurrence, including references inside f-strings. 30
  built-in abbreviation pairs (`idx`/`index`, `tmp`/`temp`, `cnt`/`count`,
  `buf`/`buffer`, `cfg`/`config`, …).
- **en — English comment words**: 30 synonym pairs (`init`/`initialize`,
  `calc`/`calculate`, `sync`/`synchronize`, …); whole-word, lowercase-exact
  matches inside comments only.
- **zh — Chinese comment words**: Chinese inside comments reuses the jieba
  engine and the Chinese codebook.

Identifier eligibility is deliberately conservative (correctness over
capacity): a variant becomes a site only if it is the *only* variant of its
group appearing in the file and every occurrence is "plain" — not on an
`import` line, not an attribute access (`str.index` is never touched), not a
`def`/`class` name, not in a parameter list or `lambda` parameters, not a call
keyword argument (`f(idx=1)`), and not an f-string debug specifier
(`f"{idx=}"`). If any condition fails, the whole group is skipped untouched.
Tool comments (`# type:`, `# noqa`, shebangs, coding declarations) are always
skipped.

## Capacity

Capacity ≈ the number of words that hit the codebook and pass the stability
test — 1 bit per site. An N-byte payload needs `(N+2)×8` bits:

| Payload | Bits needed |
|---|---|
| empty (pure presence marker) | 16 |
| `42` | 32 |
| `id:42` | 56 |
| 4 Chinese characters (12 UTF-8 bytes) | 112 |

Everyday narrative Chinese averages roughly 4–8 sites per 100 characters.

## Security model

- **The seed is the key.** The built-in `DEFAULT_SEED`
  (`"nlp-watermark-default"`) is public: anything embedded with it can be
  extracted, located, and stripped by anyone. Always pass your own seed for
  real use, and store and distribute it like key material.
- **Threat model** — this is a provenance/tracing tool for mostly-intact
  content, **not an adversarially robust watermark**: wholesale paraphrasing,
  translation, or synonym reshuffling destroys the mark. Limited local edits
  are tolerated by the majority vote and reflected in the agreement metric.
- Extraction with the wrong seed fails (per-group permutation + frame
  whitening), and the false-positive probability on clean text is estimated
  and reported (`fp_estimate`).

## Version consistency

Site detection depends on jieba's dictionary state and on the codebook
content. The embedder and the extractor must run the **same jieba version**
(pinned at 0.42.1 — do not loosen the pin) and the **same codebook**.
`nlp-watermark codebook info` prints the codebook version and sha256; compare
them on both sides. Mismatches can make extraction fail.

## Limitations

- Fragment recovery needs at least one frame length of site bits. Cut at
  sentence boundaries when possible — sites in clauses cut mid-sentence may be
  lost (usually absorbed by the majority vote).
- Watermarking pins each site word to the variant matching its bit, so some
  synonym choices read as stylistically "fixed".
- **Code**: renaming sees only the current file — `getattr(x, "idx")`,
  `__all__` strings, and cross-module references are invisible. The exclusion
  rules block the most common API surfaces (function/class names, parameters,
  kwargs, attributes, imports); the residual risk is a renamed module-level
  public variable. Audit the result or use a custom codebook when marking
  published library source.
- **Code**: fragment extraction is weaker than for text — identifier sites
  depend on a whole-file view (the exclusivity check), so cutting a fragment
  changes the id site set; comment sites (en/zh) remain robust.
- **Code**: docstrings and string literals are not carriers; English comment
  matching is lowercase-exact (v1 scope).

## CLI reference

| Subcommand | What it does |
|---|---|
| `analyze` | Report capacity and sites for text |
| `embed` | Embed a payload into text (`-p`, `--seed`) |
| `extract` | Blind-extract from marked text or a fragment |
| `codebook info` / `codebook validate` | Show / validate a codebook (version, sha256) |
| `demo` | Serve the local web demo |
| `code analyze` / `code embed` / `code extract` | The same operations for Python source (`--zh-codebook` overrides the Chinese comment codebook) |

Input defaults to stdin and embed output to stdout, so
`nlp-watermark embed … | nlp-watermark extract …` pipes cleanly. `--json`
emits structured results.

Exit codes:

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | Other error |
| 2 | Insufficient capacity, payload too large, or unparseable source |
| 3 | Extraction failed |
| 4 | Invalid codebook |

## Development

```bash
uv sync                       # install (uv provisions Python 3.14 if needed)
uv run pytest                 # full suite: roundtrips, fragments, fuzz, cross-process symmetry
uv run nlp-watermark demo     # local demo at http://127.0.0.1:8765
```

Module map (text pipeline): `framing` (frame/CRC) → `keying` (seed PRF) →
`codebook` (validation) → `tokenizer` (blocking + deterministic segmentation)
→ `engine` (site detection, shared by embed/extract) → `recover`
(alignment/folding/confidence) → `embed` / `extract` → `cli` / `webdemo`.
The code scenario lives in `nlp_watermark/code/` (`lexer` → `codebook` →
`engine` → `embed` / `extract`) and shares `framing`/`keying`/`recover` with
the text pipeline.

Contributions welcome — see [CONTRIBUTING.md](CONTRIBUTING.md). If you want to
extend the Chinese codebook, first read the codebook curation discipline
section in the [Chinese README](README.zh-CN.md); the inclusion criteria are
inherently about Chinese linguistics, so that copy is authoritative.

## License

[MIT](LICENSE)
