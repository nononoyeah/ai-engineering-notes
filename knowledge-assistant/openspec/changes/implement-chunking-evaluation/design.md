# Design

## Context

动机见 `proposal.md` 的 Why，行为要求见 `specs/chunking-evaluation/spec.md`。

当前可复用的现状：

- `chunk_document()` 输出携带 `heading_path`、页码/节范围、偏移和 `chunk_size` 的 `Chunk`；`validate_chunks()` 已覆盖正文切片一致性与全部溯源字段（评审指出的五项检查已在 `0eef3f4` 落实，`49681d6` 全量验证通过，本轮无需再补）。
- `extract_markdown_content()` 提供按标题切分的解析结果，各节 `cleaned_text` 已完成清洗。
- `document-chunking` 设计中明确"固定长度切分仅作为后续实验对照"——本轮实验对照的正是它。

评审确认的验证框架：整文档 Baseline、固定长度、结构感知三种策略共用同一份 Markdown 解析结果；只比分块，不引入 Embedding；人工评估项不在本轮自动化。

## Goals / Non-Goals

**Goals:**

- 三种策略在同一输入上产出形状统一的块记录，指标口径一致，报告可复现。
- 评测代码与生产模块隔离：`backend/modules/chunk/` 零改动，评测结论直接服务 Chunking v1 冻结决策。

**Non-Goals:**

- 不实现代码块/表格感知切分，不在评测中自动判断语义完整性。
- 不调整 Chunking v1 的算法和默认参数。
- 不做 PDF 评测和多文档批量评测。

## Decisions

### 1. 评测代码放 `tests/chunk_evaluation/`，不进 backend

**决定：** 目录结构与评审建议一致：`fixtures/`（样例）、`strategies.py`、`metrics.py`、`run_evaluation.py`、`README.md`。所有模块文件不带 `test_` 前缀，pytest 不收集。

**原因：**

- fixed_size 是实验对照而非生产策略，放进 `modules/chunk` 会推翻上一变更"等出现第二种生产策略再拆目录"的决定；评测本身也是一次性实验产物。
- 目录名 `chunk_evaluation` 与文件名前缀约定天然避免 pytest 误收集。

**备选方案：**

- 策略进 `modules/chunk/strategies/`：为一次对比实验引入生产抽象，违背 YAGNI；若未来 fixed_size 成为生产策略再迁移。

### 2. 三策略统一输入与输出形状

**决定：**

- 输入：`extract_markdown_content()` 解析同一份样例得到的 `DocumentContent`。
- 输出：统一的轻量记录 `ChunkRecord`（content、length、heading_path、来源信息描述），定义在 `strategies.py`。`structure_aware` 把 `Chunk` 转为记录；`baseline` 和 `fixed_size` 构造记录。
- **baseline**：全文 = 各节 `cleaned_text` 以 `\n\n` 连接，单一记录，heading_path 标记为混合（空），来源标记为整篇。
- **fixed_size**：对同一全文按 `chunk_size` 滑窗切分，相邻块重叠取自前块结尾的至多 `overlap` 字符（与结构感知的 Overlap 语义一致：后块开头含前块结尾切片）；块不携带标题路径（如实呈现保留率 0），来源标记为整篇加偏移。

**原因：**

- 统一记录形状让 `metrics.py` 对三种策略用同一套代码统计，避免口径漂移。
- baseline 全文用 `\n\n` 连接各节，与 fixed_size 共用同一份文本，保证两个对照之间也可比。

**备选方案：**

- 三策略都输出 `Chunk`：baseline 和 fixed_size 不满足 `Chunk` 的溯源约束（跨节、无标题路径），强行构造会污染数据模型的语义。

### 3. 指标定义与来源追溯完整性的计算

**决定：** `metrics.py` 统计六项指标：

| 指标 | 定义 |
|---|---|
| 块数量 | 记录条数 |
| 平均块长度 | 全部块字符数之和 / 块数量 |
| 最大块长度 | max(len(content)) |
| 重叠字符总量 | 块间共享字符数：结构感知按 (end - start) 与前块区间的重叠；fixed_size 按窗口重叠；baseline 恒 0 |
| 标题路径保留率 | 非空 heading_path 的块占比 |
| 来源追溯完整性 | 结构感知：`validate_chunks()` 通过为 1，否则 0；baseline / fixed_size：标明 N/A（不产出可校验的溯源） |

**原因：**

- 来源追溯完整性复用现有校验器，让评测自带一次结构感知输出的不变式自检。
- baseline / fixed_size 的 N/A 如实呈现，不用编造的通过率。

**备选方案：**

- 为 fixed_size 实现节级溯源映射（把窗口反查所属节）：增加实现量且不是对照目的——对照本来就是要展示"无结构信息时来源不可追溯"。

### 4. 报告格式与人工评估项

**决定：** `run_evaluation.py` 在项目根目录以 `python tests/chunk_evaluation/run_evaluation.py` 运行，写 `output/chunk_evaluation.json` 与 `output/chunk_evaluation.md`：

- Markdown 报告核心是评审给出的对比表（六项指标 × 三策略），行内数值与 JSON 一致。
- 段落/句子完整性、代码块/表格完整性两行填"人工评估"，报告在表格后附各策略块内容摘要（前若干块全文 + 超长段/代码块/表格所在块），供人工检查。
- 报告固定列三条已知限制：按字符计数、代码块与表格无感知切分、PDF 软换行不重组（本轮仅 Markdown）。
- 确定性：全流程无随机、无时间戳，重复运行报告内容一致（文件可重复覆盖）。

**原因：**

- JSON 供程序读取，Markdown 供人读和贴文章；两格式同源生成，数值必然一致。

### 5. 评测样例自写，不复制真实文档

**决定：** `evaluation_sample.md` 手工构造：一个总标题 + 三章（概念/示例/限制），其中一章含 700+ 字超长段落，一章含 Python 代码块和 Markdown 表格，总清洗文本 2000+ 字符，保证结构感知策略产出多块且覆盖各切分层级。

**原因：**

- 自写样例无版权问题，要素覆盖可控，长度可精确设计以触发段落/句子/硬切各路径。

### 6. PDF 真实文档评测：`--pdf` 模式与确定性抽样

**决定：**

- `run_evaluation.py` 支持两种模式：无参数为 Markdown 模式（行为与报告文件名完全不变）；`--pdf <路径>` 为 PDF 模式，调用 `extract_pdf_content()`，报告输出 `chunk_evaluation_pdf.json/.md`。
- PDF 样例用一本真实技术书（423 页，本机路径命令行传入，不入库）。策略层零改动：三种策略只认 `DocumentContent`，仅 `ChunkRecord.source` 的单位词按来源类型显示"节/页"。
- PDF 模式的标题路径保留率如实显示 0%，表格后加说明行（解析层不产出标题路径，不代表结构感知失效）。
- 全书块数达数百，块明细不做全量输出，改为确定性均匀抽样（每策略 12 块，索引按等距规则计算，无随机）。
- PDF 模式的人工评估观察重点：跨页段落切断（结构感知 v1 不跨页合并）、固定长度完全无页码溯源、页眉页脚与软换行排版噪声。

**原因：**

- 真实书才有排版噪声和跨页语义连续性问题，合成 PDF 复现不了这些对照点。
- 抽样而非全量：423 页全量块明细报告超过 300 KB，人工不可读；等距抽样可复现且覆盖全书分布。

**备选方案：**

- 合成多页 PDF：可控但缺少页眉页脚、软换行、跨页断句等真实噪声，观察价值低。
- 全量块明细：报告体量不可读。

## Risks / Trade-offs

- [人工评估主观] → 报告附块内容原文，评估结论由使用者确认后记录，评测脚本不代填。
- [fixed_size 会从句中截断] → 这正是对照要暴露的差异，报告如实呈现最大长度与重叠，不美化。
- [Markdown-only 评测] → 已按评审确认扩展 PDF 真实文档评测；报告限制一节仍说明 Markdown 样例为自写文档。
- [PDF 评测使用真实出版物] → 报告含原文抽样片段，仅存本机 `output/`，不提交 Git；书籍路径命令行传入，不入库。
- [评测目录在 tests/ 下可能被误认为测试] → README 说明运行方式；文件无 `test_` 前缀，pytest 不会收集。

## Migration Plan

纯新增目录，回滚时删除 `tests/chunk_evaluation/` 与 `output/chunk_evaluation.*` 即可。

实施顺序：

1. 编写 `fixtures/evaluation_sample.md` 并用解析器验证要素覆盖。
2. 实现 `strategies.py`（ChunkRecord + 三策略）。
3. 实现 `metrics.py`（六项指标）。
4. 实现 `run_evaluation.py`（JSON + Markdown 报告）。
5. 编写 `tests/chunk_evaluation/README.md`，运行评测产出报告。
