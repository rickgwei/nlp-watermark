# nlp-watermark · 语义保持型文本/代码水印

[English](README.md) | **简体中文**

[![CI](https://github.com/rickgwei/nlp-watermark/actions/workflows/ci.yml/badge.svg)](https://github.com/rickgwei/nlp-watermark/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.14+](https://img.shields.io/badge/python-3.14%2B-blue.svg)](https://www.python.org/downloads/)

对输入内容在**不改变语义**的前提下嵌入水印信息（最长 255 字节），支持**盲提取**
（无需原文）还原载荷，截取片段也能尽力恢复。两个场景共用同一套帧编码 / 密钥
调度 / 片段恢复管线：

- **中文文本**：分词后同义词/等价词替换（如「一笼包子」→「一屉包子」编码 1 bit）
- **Python 代码**：标识符同义组改名（`idx`↔`index`、`tmp`↔`temp`）+ 注释同义
  替换（中文词复用文本引擎，英文词如 `init`↔`initialize` 用代码码本）

```text
原文:   早晨我打算去买一笼包子。
水印后: 早晨我打算去买一屉包子。      # 笼 → 屉 承载 1 bit
```

## 效果预览

内置 Web 演示页截图（`uv run nlp-watermark demo`）：

**向中文文本嵌入 `id:42`**——高亮词为码本位点，深色表示为承载 bit 而改写，
浅色表示原词恰好已匹配 bit：

![在演示页向中文文本嵌入水印](docs/demo-embed.png)

**从片段盲提取**——去掉首尾各一句后，仍以高置信度还原载荷，并给出副本数 /
bit 一致率 / 误报概率估计：

![从文本片段盲提取水印](docs/demo-extract.png)

**Python 源码水印**——标识符按同义组改名（`buf`→`buffer`、`msg`→`message`），
注释词同义改写（`init`→`initialize`、`calc`→`calculate`），代码行为不变：

![向 Python 源码嵌入水印](docs/demo-code.png)

## 特性

- **任意短文本载荷**：自动转 bit 流，带长度头 + CRC-8 校验（最长 255 字节）
- **碎片提取**：只截取水印文本的一部分也能尽力恢复，并给出副本数 / bit 一致率 /
  误报概率估计等**置信度指标**
- **seed 密钥**：不同场景用不同 seed，位点 bit 映射与帧白化都由 seed 派生，
  错误 seed 提取不出水印
- **强制自校验**：每次嵌入后立即完整提取一遍比对，保证输出的水印可无损还原
- **轻依赖**：纯 Python，运行时仅依赖 jieba，附带 `py.typed` 类型标注

## 环境要求

- Python ≥ 3.14（推荐用 [uv](https://docs.astral.sh/uv/) 管理，可自动装好
  Python）
- 运行时仅依赖 jieba，**锁定 0.42.1**。此锁定不可放松：位点判定依赖分词的精确
  行为，嵌入端与提取端必须使用同一 jieba 版本（见下文「版本一致性要求」）。

## 安装

克隆后用 uv 同步（试用与开发推荐）：

```bash
git clone https://github.com/rickgwei/nlp-watermark.git
cd nlp-watermark
uv sync
uv run nlp-watermark --help
```

把 CLI 装成独立工具：

```bash
uv tool install git+https://github.com/rickgwei/nlp-watermark.git
```

作为库使用（需 Python ≥ 3.14，暂未发布到 PyPI）：

```bash
pip install git+https://github.com/rickgwei/nlp-watermark.git
```

## 快速上手

### CLI · 文本

```bash
# 分析容量（约 1 bit / 可换词；载荷需要 (字节数+2)×8 bit）
uv run nlp-watermark analyze -i input.txt

# 嵌入（水印文本走 stdout，统计走 stderr，可直接管道）
uv run nlp-watermark embed -p "id:42" --seed prod-2026 -i input.txt -o marked.txt

# 提取（完整文本或片段均可）
uv run nlp-watermark extract --seed prod-2026 -i marked.txt

# 码本工具
uv run nlp-watermark codebook info
```

`--json` 输出结构化结果。子命令与退出码详见下文「CLI 参考」。

### CLI · Python 代码

```bash
# 分析源码容量与位点
uv run nlp-watermark code analyze -i app.py

# 嵌入 / 提取（--zh-codebook 可单独覆盖注释中文码本）
uv run nlp-watermark code embed -p "team:42" --seed prod-2026 -i app.py -o marked.py
uv run nlp-watermark code extract --seed prod-2026 -i marked.py
```

源码无法词法分析（如未终结字符串）时退出码为 2，JSON error code 为
`source_parse`。提取端对残缺片段容错，不要求可解析。

### Web 演示

```bash
uv run nlp-watermark demo --port 8765
```

打开 http://127.0.0.1:8765（仅绑定本机），可在页面上交互体验文本与代码两种
模式的嵌入/提取。

### 库 API

```python
import nlp_watermark

r = nlp_watermark.embed(text, "id:42", seed="prod-2026")   # EmbedResult
e = nlp_watermark.extract(r.text, seed="prod-2026")        # ExtractResult
e.payload_text   # "id:42"
e.confidence     # "高" / "中" / "低"
e.copies, e.agreement, e.fp_estimate                # 置信度指标
nlp_watermark.analyze(text).capacity_bits                  # 容量报告

# 代码场景
r = nlp_watermark.embed_code(source, "team:42", seed="prod-2026")  # EmbedResult
e = nlp_watermark.extract_code(r.text, seed="prod-2026")           # ExtractResult
nlp_watermark.analyze_code(source).capacity_bits                   # 容量报告
```

失败抛异常：`CapacityError`（容量不足，含差额）、`ExtractionError`
（`.reason` ∈ no_sites / insufficient_bits / crc_mismatch）等。

## 工作原理

```
嵌入:  原文 ─分块─> 汉字块 ─jieba─> token ─码本命中─> 位点序列
       载荷 ─[LEN‖UTF-8‖CRC-8]─> 帧 ─seed白化─> bit 流 ─循环重复─> 逐位点选变体
提取:  同样的位点判定 ─读变体─> bit 流 ─对齐搜索+模L折叠+多数投票─> 帧 ─校验─> 载荷
```

1. **码本**：50 组语义等价可换词（副词/连词/方位词/量词等），组内顺序即规范
   顺序，变体下标即 bit 值。带搭配限制的组（如 笼/屉）有上下文白名单 guard，
   只在后继词安全时（「一笼**包子**」）才构成位点，「一笼鸟」不受影响。
2. **分词一致性**（正确性的核心）：嵌入与提取调用**同一个**位点判定函数。对每
   个汉字子句枚举全部变体指派并重新分词，任何指派会改变切分的子句**整块弃用、
   一字不动**（全有或全无），因此两侧位点序列必然一致；嵌入后还会强制自校验。
3. **碎片提取**：帧在全部位点上首尾相接循环重复。提取端不知道片段起点相位，
   对每个假设起点读长度头、按帧长折叠片段 bit 流、逐相位多数投票重建帧，CRC +
   UTF-8 双重校验。只要片段位点 bit 数 ≥ 帧长即可恢复（不要求含连续完整副本），
   局部篡改由多数投票容忍并如实反映在一致率里。
4. **seed**：HMAC-SHA256 PRF。每组「词→bit」映射按 `PRF(seed, group_id)` 置换
   （与位置无关，碎片友好）；帧 bit 流按帧内相位与 `PRF(seed)` 密钥流异或白化。

### 代码载体与标识符规则

对 Python 源码做词法分析（标准库 `tokenize`，零新依赖），三种载体位点合并为
一条 bit 流：

- **id · 标识符改名**：一个不同名标识符 = 一个位点，改名时重写其**全部**出现
  处（含 f-string 插值内的引用），语义不变。内置 30 组常见缩写对
  （idx/index、tmp/temp、cnt/count、buf/buffer、cfg/config …）。
- **en · 注释英文词**：内置 30 组同义对（init/initialize、calc/calculate、
  sync/synchronize …），只匹配注释内整词（最大化字母串精确等值，小写敏感）。
- **zh · 注释中文词**：注释中的中文直接复用文本场景的 jieba 引擎与中文码本。

**标识符可用性规则（保守优先，正确性 > 容量）**：组内某变体要成为位点，必须
**独占存在且全部出现平凡**——文件中恰好该组的一个变体作为标识符出现、其余变体
零出现（防止改名合并两个变量），且它的每次出现都不在以下上下文中：`import`
行、`.` 属性访问（`str.index` 绝不会被碰）、`def`/`class` 名、函数参数表
（含注解与默认值）、`lambda` 参数、调用关键字实参（`f(idx=1)`）、f-string
调试符（`f"{idx=}"` 改名会改变输出）。任一条件不满足则**整组弃用、一字不动**。
工具注释（`# type:`、`# noqa`、shebang、coding 声明等）整条跳过。

## 容量参考

容量 ≈ 文本中命中码本且通过稳定性测试的词数（每词 1 bit）。载荷 N 字节需要
`(N+2)×8` bit：空载荷（纯存在标记）16 bit，"42" 32 bit，"id:42" 56 bit，
12 字节中文（4 个汉字）112 bit。日常叙事文平均每百字约 4–8 个位点。

## 安全模型

- **seed 即密钥**：内置默认 seed（`"nlp-watermark-default"`）是公开的，用默认
  seed 嵌入的水印任何人都能提取、定位甚至清除。正式使用务必传入自定义 seed，
  并按密钥材料的标准妥善保管与分发。
- **定位**：这是面向大体完整内容的**保护/溯源工具**，不是抗攻击水印——整段
  改写、翻译、同义词重排会破坏水印；少量局部篡改可由多数投票容忍，并如实反映
  在一致率指标里。
- 错误 seed 提取不出水印（组内置换 + 帧白化），对干净文本的误报概率会被估计
  并报告（`fp_estimate`）。

## 版本一致性要求

位点判定依赖 jieba 词典状态与码本内容。**嵌入端与提取端必须使用相同的
jieba 版本（已 pin 0.42.1）与相同的码本**（`nlp-watermark codebook info` 显示
sha256 与版本，两端应一致），否则可能提取失败。

## 局限

- 碎片提取要求片段位点 bit 数 ≥ 帧长；截取时尽量在句子边界，句中截断的首尾
  子句位点可能受损（多数投票通常可容忍）。
- 水印会把位点词固定为 bit 对应的变体，文风上表现为某些同义词选择被「钉死」。
- **代码**：改名只见本文件——`getattr(x, "idx")`、`__all__` 字符串、跨模块引用
  不可见。上述排除规则挡住了最常见的 API 面（函数/类名、参数、kwarg、属性、
  import），残余风险是**模块级公开变量**被改名——对外发布的库源码请自查或用
  自定义码本。
- **代码**：片段提取弱于文本场景——标识符位点依赖全文件视角（独占存在判定），
  截取片段会改变 id 位点集合；注释位点（en/zh）则稳健，注释密集的片段仍可恢复。
- **代码**：文档字符串与字符串字面量不做载体；英文词只做小写精确匹配（v1 范围）。

## CLI 参考

| 子命令 | 作用 |
|---|---|
| `analyze` | 分析文本容量与位点 |
| `embed` | 向文本嵌入载荷（`-p`、`--seed`） |
| `extract` | 从水印文本或片段盲提取 |
| `codebook info` / `codebook validate` | 查看 / 校验码本（版本、sha256） |
| `demo` | 启动本地 Web 演示页 |
| `code analyze` / `code embed` / `code extract` | 代码场景的对应操作（`--zh-codebook` 可覆盖注释中文码本） |

输入缺省 stdin，embed 输出缺省 stdout，可直接
`nlp-watermark embed … | nlp-watermark extract …` 管道串联；`--json` 输出
结构化结果。

退出码：

| 退出码 | 含义 |
|---|---|
| 0 | 成功 |
| 1 | 其他错误 |
| 2 | 容量不足 / 载荷超限 / 源码无法解析 |
| 3 | 提取失败 |
| 4 | 码本无效 |

## 开发

```bash
uv sync                       # 安装依赖（uv 会自动准备 Python 3.14）
uv run pytest                 # 全量测试（含 roundtrip、碎片、fuzz、双进程对称性）
uv run nlp-watermark demo     # 本地演示页 http://127.0.0.1:8765
```

模块结构：`framing`（帧/CRC）→ `keying`（seed PRF）→ `codebook`（码本校验）→
`tokenizer`（分块+确定性分词）→ `engine`（位点判定，嵌入/提取共用）→
`recover`（对齐/折叠/置信度）→ `embed` / `extract` → `cli` / `webdemo`。

代码场景在 `nlp_watermark/code/` 子包：`lexer`（tokenize 精确坐标 + 出现处分类）→
`codebook`（标识符/英文注释两节码本）→ `engine`（三载体位点枚举，嵌入/提取
共用）→ `embed` / `extract`；`framing`/`keying`/`recover` 与文本场景共用。

欢迎贡献，流程见 [CONTRIBUTING.md](CONTRIBUTING.md)（英文）。改动码本前请先
读下一节。

## 码本筛选纪律（扩充码本前必读）

收词标准：**单一句法角色、无跨义项多义、语域接近、双向替换都自然**。

已知的排除案例（并说明原因，避免复收）：

| 排除词 | 原因 |
|---|---|
| 一般 | 「成绩一般」= 平庸义，与「一般来说」不同义项 |
| 尽管 | 「你尽管吃」= 任凭义 |
| 一起 | 「一起事故」= 量词义 |
| 一定 | 「一定的成绩」= 某种程度义 |
| 以为 | 隐含「误认为」，≠ 认为 |
| 可以 | 许可义 ≠ 能够的能力义 |
| 帮忙 | 离合词，句法与「帮助」不同 |
| 十分 | 「三点十分」时间义（切分即 `三点\|十分`） |
| 忽然/突然 | 突然可作形容词：「很突然」→「很忽然」不通顺（v1.0 已剔除） |
| 平时/平常 | 平常可作形容词：「太平常了」→「太平时了」不通顺（v1.0 已剔除） |

残余已知风险（低频、保留但记录）：「了解个**大概**」名词用法、「一切**依旧**」
谓词用法。稳定性测试只保证分词可逆，不保证语法通顺——语义安全靠人工筛选。

修改码本后运行 `uv run nlp-watermark codebook validate` 校验四条硬规则（一词一组 /
纯汉字 / guard 白名单与组词零交集 / 组大小 2^k），并跑 `uv run pytest`。

## 许可证

[MIT](LICENSE)
