# 文档分块模块

## 1. 模块简介

本模块将文档解析结果（`DocumentContent`）分块为大小受控、结构可追溯的知识块（`Chunk`），作为后续 Embedding 和检索的统一输入。

当前支持：

- PDF（按页）和 Markdown（按节）解析结果的统一分块。
- 结构感知的递归切分：自然段 → 句子 → 长度兜底，逐级收紧。
- 段内短片段合并、末尾短残余并回前块。
- 同段相邻块之间的 Overlap。
- 空白页和只有标题行的节自动跳过，且不占用块序号。
- 每个块保留标题路径、来源段范围和段内字符偏移，可追溯到清洗后文本。
- 同一输入与配置重复分块，输出完全一致（含块标识）。
- 独立的分块结果校验函数。

暂不支持：

- 跨段（跨页 / 跨节）合并：短段保持单块，不与相邻段合并。
- Token 数量校验：当前按字符计数。
- Embedding 输入构造（标题路径与正文如何组合）。
- PDF 章节识别（PDF 块没有标题路径）。

## 2. 文件结构

```text
modules/chunk/
├── __init__.py
├── models.py      # Chunk、ChunkConfig、ChunkConfigError
├── chunker.py     # chunk_document() 与递归分块算法、ChunkingError
├── validator.py   # validate_chunks() 与 ChunkValidationError
└── README.md
```

## 3. 数据结构

### Chunk

| 字段 | 类型 | 说明 |
|---|---|---|
| chunk_id | str | 块标识，格式为 `{document_id}::{chunk_index}`，确定性生成 |
| document_id | str | 所属文档标识。shortcut: 暂用文件名，同名文件会冲突，接入文档管理模块后替换为真实文档 ID |
| content | str | 块正文，等于来源段 `cleaned_text` 在偏移区间上的切片 |
| chunk_index | int | 块序号，整份文档内从 0 连续递增；跳过的段不占序号 |
| heading_path | str | 来源节的标题路径（如 `一级 > 二级`）；PDF 为空字符串 |
| source_type | str | 来源类型：`"pdf"` 或 `"markdown"` |
| source_file | str | 来源文件名 |
| page_start / page_end | int | 来源段序号范围：PDF 为页码，Markdown 为节序号。当前恒相等（每块只来自一个段），跨段合并为预留语义 |
| start_offset / end_offset | int | 块正文（含 Overlap 前缀）在来源段 `cleaned_text` 中的字符区间，`content == cleaned_text[start_offset:end_offset]` |
| chunk_size | int | 块正文字符数，等于 `len(content)` |
| chunking_version | str | 分块版本号，默认 `"v1"`；调整算法或参数语义时递增 |

### ChunkConfig

| 参数 | 默认值 | 说明 |
|---|---|---|
| chunk_size | 600 | 目标块大小（字符），贪心打包和硬切的基准 |
| chunk_overlap | 100 | 相邻块重叠（字符），0 表示无重叠 |
| min_chunk_size | 150 | 块大小软下限：段内可合并的短片段合并后不低于该值 |
| max_chunk_size | 800 | 块大小硬上限：任何块不超过该值 |

构造时校验所有参数为整数（浮点数、布尔值和 `None` 均拒绝——`bool` 是 `int` 的子类，会被单独排除）、`0 < min_chunk_size <= chunk_size <= max_chunk_size` 且 `0 <= chunk_overlap < chunk_size`，违规抛 `ChunkConfigError`，错误信息指明具体参数。

## 4. 分块规则

对每个来源段（PDF 页 / Markdown 节）独立执行：

1. 清洗后文本为空（空白页）或 Markdown 节只有标题行没有正文 → 跳过。
2. 段长不超过 `chunk_size` → 整段单块（短于下限的段也保持单块，不跨段合并）。
3. 段长超过 `chunk_size` → 按空行切自然段，贪心打包相邻自然段至不超过 `chunk_size` 结算一块。
4. 单个自然段超过 `chunk_size` → 按句末标点切句（`。！？；` 与 `!?;`，不含英文句点），句子贪心打包。
5. 单句超过 `max_chunk_size` → 按 `chunk_size` 硬切。
6. 打包后的末尾残余低于 `min_chunk_size` 且可并入前块（合计不超过 `max_chunk_size`）→ 并回前块；否则独立成块（软下限）。
7. Overlap：同段相邻两块，后块正文开头拼接前块结尾至多 `chunk_overlap` 字符的原始切片，拼接后总长不超过 `max_chunk_size`；跨自然段边界时切片包含中间的分隔空行。首个块无前缀。
8. 块序号在整份文档内从 0 连续递增。

## 5. 调用示例

在项目根目录执行：

```python
from backend.app.document_parser.markdown_parser import extract_markdown_content
from backend.modules.chunk.chunker import chunk_document
from backend.modules.chunk.models import ChunkConfig

# 解析 Markdown（PDF 使用 extract_pdf_content，用法相同）
document = extract_markdown_content("笔记.md")

# 使用默认配置分块
chunks = chunk_document(document)

# 或自定义配置
chunks = chunk_document(
    document,
    ChunkConfig(chunk_size=600, chunk_overlap=100),
)

print(f"块数量：{len(chunks)}")
for chunk in chunks:
    print(f"\n第 {chunk.chunk_index} 块（{chunk.chunk_id}）：")
    print(f"标题路径：{chunk.heading_path or '（无标题）'}")
    print(f"来源段：{chunk.page_start}，偏移：{chunk.start_offset}-{chunk.end_offset}")
    print(chunk.content)
```

分块结果入库前可以校验：

```python
from backend.modules.chunk.models import ChunkConfig
from backend.modules.chunk.validator import validate_chunks

validate_chunks(chunks, ChunkConfig(), document)  # 全部合规返回 None，违规抛 ChunkValidationError
```

`validate_chunks()` 逐块校验以下规则，违规时错误信息指明块序号与违规项：

1. 正文非空，`chunk_size` 与正文长度一致且不超过上限。
2. 块序号从 0 连续。
3. 来源段范围在文档段范围内且不跨段（每块只来自一个来源段）。
4. 偏移量区间在来源段清洗后文本长度内且有效。
5. 正文与来源段清洗后文本在偏移区间上的切片一致。
6. `document_id`、`source_file` 与来源文档一致，`chunk_id` 符合 `{document_id}::序号` 格式。

## 6. 异常说明

| 异常 | 定义位置 | 触发场景 |
|---|---|---|
| ChunkConfigError | models.py | 配置自相矛盾（下限大于目标/上限、重叠不小于目标、零或负值） |
| ChunkingError | chunker.py | 解析结果没有任何可分块内容 |
| ChunkValidationError | validator.py | 分块结果存在空正文、超上限、序号不连续、偏移越界、正文与来源切片不一致或溯源字段不一致等违规 |

## 7. 测试

在项目根目录执行：

```powershell
python -m pytest tests/test_chunk_models.py tests/test_chunker.py -v
```

## 8. 当前功能限制

1. 长度按字符计数：中文约 600 汉字接近 Embedding 模型窗口上限，英文 600 字符约 100–120 个单词，信息量偏薄；英文为主的文档建议调大 `chunk_size`。接入 Embedding 后改为按 Token 计数。
2. 英文句点不作为句子边界（避免小数、URL 误切），英文超长段会落在长度硬切边界。
3. 分块对代码块无感知，超过上限的代码块会被硬切。
4. PDF 的软换行不重组，段落按空行识别。
5. 纯标题节的跳过基于井号式标题行判断，Setext 写法（下划线式标题）的纯标题节不会被跳过，会产生一个很小的块。
6. `document_id` 暂用文件名，同名文档会冲突，待文档管理模块提供真实 ID。
