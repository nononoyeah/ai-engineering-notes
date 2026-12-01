# Design

## Context

动机见 `proposal.md` 的 Why，行为要求见 `specs/document-chunking/spec.md`。

当前解析链路已完成，可复用的现状：

- `backend/app/document_parser/` 产出 `DocumentContent`（filename、total_pages、source_type、pages）和 `PageContent`（page_number、text、cleaned_text、heading_path、heading_level）。PDF 的段是页、Markdown 的段是按标题切分的节，两种格式的段结构一致，分块器可以统一处理。
- `cleaned_text` 已经完成空白规范化：连续空行压缩为一个空行、行尾空白清理。Markdown 的清洗还保留了语法和代码块内容。分块直接消费 `cleaned_text`，不再引入独立的 normalizer。
- `backend/modules/` 下的 chunk、document、embedding、retrieval、chat 目录均已创建但为空，本变更只填充 `chunk`。
- `backend/requirements.txt` 现有 markdown-it-py、PyMuPDF、pytest；分块只用标准库，无新增依赖。

已知约束：

- PDF 解析结果 `heading_path` 全空、`heading_level` 全 0，第一版接受没有标题路径的 PDF 块。
- Markdown 某节紧跟下一个标题时，该节的 `cleaned_text` 可能只有标题行本身（如 `# 一级标题` 后直接是 `## 二级标题`）。
- PDF 原始文本可能存在排版软换行（一行结束不代表句子结束），`clean_text` 只压缩空行，不做换行重组。

## Goals / Non-Goals

**Goals:**

- 一种分块算法同时服务 PDF 和 Markdown，输入是解析结果对象，输出是可直接交给向量化模块的块列表。
- 每个块的正文、标题路径、页码/节范围和段内偏移可追溯到 `cleaned_text`，无需重新解析原文。
- 分块结果确定性：同一输入与配置重复分块，结果完全一致（含块标识），支持幂等重跑。

**Non-Goals:**

- 不做多策略框架（strategies 抽象、fixed_size 对照实现），等出现第二种生产策略再拆目录。
- 不做向量化输入构造（标题路径与正文的组合方式留给 embedding 模块对比实验）。
- 不做跨段（跨页/跨节）合并，块正文只来自单一来源段。
- 不做块结果的文件导出（JSON/TXT），块只在进程内传递。
- 不做 Token 计数与 PDF 章节识别。

## Decisions

### 1. 模块结构：4 个文件，不引入策略抽象

**决定：** `backend/modules/chunk/` 包含 `__init__.py`、`models.py`（`Chunk`、`ChunkConfig`）、`chunker.py`（`chunk_document()` 与递归算法）、`validator.py`（`validate_chunks()`）。配套 `README.md`。

**原因：**

- 第一版只有一种生产策略（结构感知递归分块），单一实现之上的 strategies 目录是空转的间接层；用户目标结构中的 `strategies/`、`normalizer.py`、`metadata.py` 留到出现真实需求时再拆。
- 清洗已由 `document_parser` 完成，块的元数据就是 `Chunk` 的字段，两个独立文件没有对应职责。

**备选方案：**

- 一步到位搭建 strategies/normalizer/metadata 完整骨架：文件数翻倍，第一版没有任何代码填充它们。

### 2. Chunk 数据模型：正文与标题路径分开，溯源字段完整

**决定：** `Chunk` 为 dataclass，字段：

- `chunk_id: str` —— 确定性标识 `f"{document_id}::{chunk_index}"`。
- `document_id: str` —— 第一版取 `document.filename`。
- `content: str`、`chunk_size: int`（`len(content)`）。
- `chunk_index: int` —— 从 0 开始，全文档连续。
- `heading_path: str`、`source_type: str`、`source_file: str` —— 直接来自解析结果。
- `page_start: int`、`page_end: int` —— 来源段序号范围，第一版恒相等。
- `start_offset: int`、`end_offset: int` —— 块 `content`（含 Overlap 前缀）在其来源段 `cleaned_text` 中的字符区间。
- `chunking_version: str = "v1"` —— 常量，调整算法或参数语义时递增。

`document_id` 暂用文件名：`shortcut: document_id 暂用文件名，同名文件会冲突，接入文档管理模块后替换为真实文档 ID`。

**原因：**

- `content` 与 `heading_path` 分开存储，向量化阶段可以自由实验"仅正文"与"标题路径 + 正文"两种输入。
- 确定性 `chunk_id` 让重跑分块可以幂等覆盖旧数据，无需随机 UUID。
- `page_start`/`page_end` 同时保留，为后续跨页合并预留语义，第一版不实现。

**备选方案：**

- 把标题路径拼进 `content`：丢失"纯正文"基线，Embedding 对比实验无法做。
- UUID4 作块标识：不可复现，重跑产生新 ID，幂等性丢失。

### 3. 分块单位：段（页/节），不跨段合并

**决定：** 每个块只来自一个 `PageContent`。段与段之间不合并，即使相邻段都很短。

**原因：**

- Markdown 节天然是语义单元，跨节合并会让 `heading_path` 归属变模糊（合并块用哪个节的路径？）。
- 段内偏移量语义保持简单：`start_offset`/`end_offset` 永远相对单一来源段。
- PDF 单页通常数百字符，接近目标块大小，跨页合并收益小。

**备选方案：**

- 跨段贪心合并提高块均长：溯源字段要变成区间列表，校验和 Embedding 元数据都跟着复杂化。

### 4. 递归分块算法：段 → 自然段 → 句子 → 长度兜底

**决定：** 对每个来源段独立执行：

1. `cleaned_text` 为空（PDF 空白页）→ 跳过。
2. Markdown 段 `heading_level > 0` 且清洗后文本剥离首尾空白后只剩标题单行 → 跳过（容忍标题前后的空白行；其标题文本已出现在后续子节或父级路径中，语义不丢失。Setext 写法的纯标题节不识别，属已知限制）。
3. 段长 ≤ `chunk_size` → 整段单块（短于 `min_chunk_size` 的段也保持单块）。
4. 段长 > `chunk_size` → 按空行（`\n\n`）切自然段；贪心打包相邻自然段至不超过 `chunk_size` 结算一块；打包结束后的残余片段若低于 `min_chunk_size` 且可并入前块（不超 `max_chunk_size`）则并回，否则独立成块（软下限）。
5. 单个自然段 > `chunk_size` → 按句子边界拆分后同样贪心打包。句末标点集为 `。！？；` 与 `!?;`，不含英文句点（避免小数、URL、缩写误切）；英文长句由长度兜底。
6. 单句 > `max_chunk_size` → 按 `chunk_size` 硬切。
7. Overlap：同段内相邻两块，后块 `content` 开头拼接前块 `content` 结尾至多 `overlap` 字符的原始切片（不对齐句界）；拼接后总长仍 ≤ `max_chunk_size`。`start_offset` 相应前移，反映含 Overlap 的真实覆盖区间。
8. 跳过段不占用 `chunk_index`，块序号在整份文档内从 0 连续递增。

**原因：**

- 切分粒度从粗到细递归收紧，保证"优先段落边界、其次句子边界、最后才硬切"的结构偏好，与规范中的切分边界要求一一对应。
- 贪心打包 + 残余并回是标准做法，规则少、可穷举测试。
- Markdown 节的 `cleaned_text` 首行本来就含标题行（解析阶段保留语法），块的 `content` 自然携带"标题 + 正文"，无需额外拼接。

**备选方案：**

- 固定长度滑窗作为默认策略：实现最简单，但会从句中任意截断，放弃已解析的结构信息。
- Overlap 对齐到句界：更优雅但需要回溯查找句边界，v1 用原始尾部切片，参数可置 0。

### 5. 配置与异常：对齐解析模块的自定义异常风格

**决定：**

- `ChunkConfig` dataclass：`chunk_size=600`、`chunk_overlap=100`、`min_chunk_size=150`、`max_chunk_size=800`，单位字符。构造后立即校验所有参数为整数（浮点数、布尔值、`None` 拒绝；`bool` 是 `int` 的子类，必须先于整数判断排除）、`0 < min_chunk_size <= chunk_size <= max_chunk_size` 且 `0 <= chunk_overlap < chunk_size`，违规抛 `ChunkConfigError`。
- `chunk_document(document, config=None)`：`config` 缺省时用默认配置；`document.pages` 为空或全部段被跳过时抛 `ChunkingError`（"没有可分块内容"）。
- 异常类定义在 `models.py`（配置）与 `chunker.py`（分块），命名与错误信息风格对齐 `PDFDocumentError`/`MarkdownDocumentError`。

**原因：**

- fail-fast 的配置校验把非法参数挡在分块之前，错误信息可测试。
- 空文档在解析层已被拦截（解析器对无文本文档抛错），分块层的兜底异常防御的是直接以编程方式构造的空 `DocumentContent`。

### 6. 校验器：独立函数，分块器自检复用

**决定：** `validator.py` 提供 `validate_chunks(chunks, config, document)`：逐块检查正文非空、`chunk_size == len(content)` 且 ≤ 上限、`chunk_index` 从 0 连续、`page_start`/`page_end` 落在文档段范围内且不跨段（`page_end == page_start`）、`start_offset`/`end_offset` 落在来源段 `cleaned_text` 长度内且区间有效、正文与来源段在偏移区间上的切片一致、`document_id` / `source_file` 与来源文档一致且 `chunk_id` 符合 `{document_id}::序号` 格式（实现评审后补充的来源一致性检查）；违规抛 `ChunkValidationError`，信息指明块序号与违规项。全部通过返回 `None`。

**原因：**

- 把规范中的校验要求落成一个可独立调用的函数，分块器的测试把它当作不变式断言复用，Embedding 模块入库前也能调用。
- 纯函数、无副作用，测试不需要构造文件。

### 7. 测试策略：内存构造，不落盘

**决定：** 新增 `tests/test_chunk_models.py`（模型默认值、字段语义、配置校验、校验器行为）与 `tests/test_chunker.py`（分块算法行为，覆盖 delta 规范全部场景）。测试直接在内存中构造 `DocumentContent`/`PageContent` 与固定中英文字符串，不写临时文件；端到端用例把 `extract_markdown_content()` / `extract_pdf_content()`（用 PyMuPDF 写入含 `china-s` 字体中文的临时 PDF）的输出直接喂给 `chunk_document()`，验证解析与分块模块衔接。不变式断言辅助函数接收所用配置，避免与固定参数绑定。

**原因：**

- 分块的输入是数据对象而非文件路径，`tmp_path` 写盘是多余步骤（解析层测试已经覆盖了文件读写）。
- 确定性、边界、偏移、Overlap 都是纯字符串断言，固定字符串即可穷举。

## Risks / Trade-offs

- [字符长度 ≠ Token 数] → 600 字符是保守经验值；Embedding 接入时增加 Token 校验并按需调参，`chunking_version` 区分新旧数据。
- [Overlap 取原始尾部切片，可能从句中开始] → 对检索质量影响有限且 `chunk_overlap` 可置 0；句界对齐留作后续优化。
- [document_id 用文件名，同名文档冲突] → 文档管理模块（modules/document）落地后替换；当前无持久化存储，风险未暴露。
- [英文句点不作为句子边界] → 英文长句走长度硬切，块边界可能落在句中；接受，避免小数与 URL 误切的更大代价。
- [代码块可能被句子/长度切分切开] → 代码块内不含中文句末标点，多数情况整体保留；极端长代码块被硬切，v1 接受，后续可复用解析器的 code_lines 信息感知切分。
- [PDF 软换行未重组] → 段落按空行识别，段内软换行原样保留在块中，句子拆分以标点为准不受影响；重组留给文档质量优化阶段。

## Migration Plan

不涉及数据迁移和线上服务切换。

实施顺序：

1. 新增 `backend/modules/chunk/models.py`（数据模型、配置与校验异常）。
2. 新增 `backend/modules/chunk/chunker.py`（递归分块算法）。
3. 新增 `backend/modules/chunk/validator.py`（分块结果校验）。
4. 新增 `tests/test_chunk_models.py`、`tests/test_chunker.py`，执行全量测试确认解析侧无回归。
5. 新增 `backend/modules/chunk/README.md`，更新项目 `README.md` 的进度与结构。

回滚策略：新增代码集中在 `backend/modules/chunk/` 和两个测试文件，回滚时整体删除即可；`document_parser` 零改动，解析链路不受影响。
