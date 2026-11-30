# Proposal

## Why

文档解析（PDF 逐页、Markdown 按标题切分）已经完成，但解析结果仍是"页/节"粒度的长文本，不能直接用于 Embedding 和检索。需要把 `DocumentContent` 转换为大小可控、结构可追溯的知识块（Chunk），向量化和检索模块才有标准输入。

直接在 `PageContent` 上做固定长度切分会丢失标题路径上下文，且标题独立成节、跨页长文等结构问题无法处理。因此先建立独立的 Chunk 数据模型和结构感知分块，再进入 Embedding 阶段。

## What Changes

- 新增 `backend/modules/chunk` 模块：将 `DocumentContent`（PDF 或 Markdown）分块为 `Chunk` 列表，PDF 和 Markdown 两种来源同时支持。
- 新增 `Chunk` 数据模型：正文（`content`）与标题路径（`heading_path`）分开存储，保留来源类型、来源文件、页码/节序号范围、块内字符偏移量、块序号、块大小和分块版本号。
- 新增分块配置 `ChunkConfig`：默认 `chunk_size=600`、`chunk_overlap=100`、`min_chunk_size=150`、`max_chunk_size=800`，长度单位为字符。
- 新增结构感知的递归分块算法：按自然段拆分，超长段按句子拆分，超长句按长度兜底切分；过短片段与相邻内容合并；相邻块之间保留 Overlap；空正文和只有标题的节不产生独立块。
- 新增分块结果校验：块大小不越过上下限、块序号连续、正文非空、正文内容可追溯到来源页/节。
- 补充分块模块的自动化测试和模块 README。

本次不涉及：

- 向量化、Embedding 输入构造（标题路径与正文如何组合留给 embedding 模块）。
- 固定长度切分策略（仅作为后续实验对照，不作为第一版交付）。
- Token 数量校验（当前用字符长度，等 Embedding 接入时再增加）。
- PDF 章节识别（TOC、字体大小推断标题路径）。
- PDF 排版换行重组和跨页段落拼接；文档质量过滤（空白页、推广页剔除）。
- 文档生命周期管理（`modules/document` 尚为空目录，`document_id` 第一版取自文件名）。

## Capabilities

### New Capabilities

- `document-chunking`: 将解析后的文档（PDF 页 / Markdown 节）转换为大小受控、结构可追溯的知识块，作为向量化与检索的统一输入。

### Modified Capabilities

无。`document-parsing` 的现有要求不受影响。

## Impact

- **Backend**：新增 `backend/modules/chunk/`（数据模型、配置、分块器、校验器）；`backend/app/document_parser/` 不做任何修改，Chunk 模块只读取其输出。
- **Tests**：新增 `tests/test_chunk_models.py`、`tests/test_chunker.py`、`tests/test_chunk_validator.py`（或合并命名）；现有解析测试不受影响。
- **Dependencies**：无新增依赖，仅使用标准库。
- **Future Integration**：`Chunk` 的 `heading_path`、页码范围和偏移量为后续 Embedding 输入构造和引用溯源提供数据；`chunking_version` 支持后续调整分块参数后区分新旧数据。
