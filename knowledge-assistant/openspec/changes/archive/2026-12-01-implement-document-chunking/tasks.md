# Tasks

## 1. 数据模型与配置

- [x] 1.1 新增 `backend/modules/chunk/__init__.py` 和 `models.py`，定义 `Chunk` dataclass（chunk_id、document_id、content、chunk_index、heading_path、source_type、source_file、page_start、page_end、start_offset、end_offset、chunk_size、`chunking_version="v1"` 默认值）和 `ChunkConfigError`；通过在 `tests/test_chunk_models.py` 中新增用例验证字段默认值和赋值语义，并通过执行 `python -m pytest tests/test_chunk_models.py -v` 验证通过。
- [x] 1.2 在 `models.py` 中定义 `ChunkConfig` dataclass（默认 600/100/150/800，单位字符）和 `ChunkConfigError`，构造后校验 `0 < min_chunk_size <= chunk_size <= max_chunk_size` 且 `0 <= chunk_overlap < chunk_size`，违规抛出指明具体参数的错误；通过在 `tests/test_chunk_models.py` 中补充用例覆盖默认值、每类非法配置（下限大于上限、目标大于上限、重叠不小于目标、零或负值）和合法自定义配置，并通过执行 `python -m pytest tests/test_chunk_models.py -v` 验证通过。

## 2. 分块算法

- [x] 2.1 新增 `backend/modules/chunk/chunker.py`，实现 `ChunkingError` 和 `chunk_document(document, config=None)` 的骨架：缺省配置用默认值，`document.pages` 为空或全部段被跳过时抛出"没有可分块内容"错误；单段长度不超过目标块大小时整段输出单块（短于下限的段同样单块、不跨段合并）；通过在 `tests/test_chunker.py` 中新增用例验证空文档报错、短文档单块、多短段各自成块、块序号从 0 连续、`document_id`/`source_file`/`source_type`/`chunk_id` 取值符合设计，并通过执行 `python -m pytest tests/test_chunker.py -v` 验证通过。
- [x] 2.2 实现段内递归拆分：按空行切自然段并贪心打包至目标块大小、残余片段低于下限时并入前块（不超上限）否则独立成块、超长自然段按句末标点（`。！？；` 与 `!?;`，不含英文句点）拆句打包、超长句按目标块大小硬切；通过在 `tests/test_chunker.py` 中补充用例覆盖多段落在自然段边界切分、超长段按句拆分、超长句硬切、段内短片段合并、全部块不超过上限、`start_offset`/`end_offset` 与来源段 `cleaned_text` 的对应区间一致，并通过执行 `python -m pytest tests/test_chunker.py -v` 验证通过。
- [x] 2.3 实现跳段与 Overlap：清洗后文本为空的页和仅含标题行的 Markdown 节不产生块且不占用块序号；同段相邻两块的后块开头拼接前块结尾至多 100 字符的原始切片，拼接后仍不超过上限，`start_offset` 前移反映真实覆盖区间，重叠配置为 0 时无重叠；通过在 `tests/test_chunker.py` 中补充用例验证空白页跳过、`# 一级标题` 后直接跟 `## 二级标题` 时前者不产块、相邻块重叠内容与长度、零重叠无重复内容，并通过执行 `python -m pytest tests/test_chunker.py -v` 验证通过。
- [x] 2.4 验证分块确定性：同一 `DocumentContent` 与同一配置重复调用 `chunk_document()` 两次，块数量、块正文、块标识完全一致；通过在 `tests/test_chunker.py` 中补充对比两次结果的用例验证，并通过执行 `python -m pytest tests/test_chunker.py -v` 验证通过。
- [x] 2.5 在 `tests/test_chunker.py` 中补充一条端到端用例：用 `tmp_path` 写入多级标题的 Markdown 文件，经 `extract_markdown_content()` 解析后直接传入 `chunk_document()`，验证块按节序排列、每块携带完整标题路径、正文与对应节的清洗后文本一致；执行 `python -m pytest tests/test_chunker.py -v` 验证通过。

## 3. 分块结果校验

- [x] 3.1 新增 `backend/modules/chunk/validator.py`，实现 `ChunkValidationError` 和 `validate_chunks(chunks, config, document)`：逐块检查正文非空、`chunk_size` 等于正文长度且不超过上限、`chunk_index` 从 0 连续、`page_start`/`page_end` 在文档段范围内、偏移量在来源段清洗后文本长度内且区间有效，全部通过返回 `None`；通过在 `tests/test_chunk_models.py` 中补充用例覆盖合法块列表通过、空正文、超上限、序号不连续、页码越界各自被检出且错误信息指明块序号，并通过执行 `python -m pytest tests/test_chunk_models.py -v` 验证通过。
- [x] 3.2 在 `tests/test_chunker.py` 的分块结果断言中调用 `validate_chunks()` 作为不变式自检（各分块用例的结果均应通过校验）；通过执行 `python -m pytest tests/test_chunker.py -v` 验证全部用例通过。
- [x] 3.3 按实现评审意见强化校验器：新增块正文与来源段切片一致性、`document_id` / `source_file` 与来源文档一致性、`page_end == page_start` 不跨段、`chunk_id` 符合 `{document_id}::序号` 格式四类检查；通过在 `tests/test_chunk_models.py` 中补充各自被检出的用例并重跑分块不变式自检，验证 `python -m pytest tests/test_chunk_models.py tests/test_chunker.py -v` 全部通过。
- [x] 3.4 按测试评审意见补强测试与输入校验：修复未进入打包逻辑的短片段合并用例（改用自定义小配置使总长超过目标块大小，断言合并块可超过目标但不超上限）；`ChunkConfig` 增加整数类型校验（拒绝浮点、布尔、`None`）并补充用例；`_is_heading_only` 容忍标题前后的空白行并补充用例；补充 Overlap 截断（段起点、上限）与跨段无重叠用例；新增 PDF 解析到分块的端到端用例（PyMuPDF 写入中文临时 PDF）；`assert_chunks_valid` 支持传入配置；通过执行 `python -m pytest tests/test_chunk_models.py tests/test_chunker.py -v` 和全量 `python -m pytest -v` 验证全部通过。

## 4. 集成验证与项目文档

- [x] 4.1 在项目根目录执行 `python -m pytest -v`，验证全部测试通过且 document-parsing 相关用例无回归。
- [x] 4.2 新增 `backend/modules/chunk/README.md`：说明模块职责、`Chunk` 字段语义（含 document_id 暂用文件名、page_start/page_end 恒相等的当前限制）、默认参数与配置规则、调用示例和异常说明；通过按文档示例实际调用 `chunk_document()` 验证说明与接口一致。
- [x] 4.3 更新项目 `README.md`：把文档分块移入已完成项，补充模块结构、用法示例和测试命令；通过按 README 步骤执行测试命令验证可复现。

## Workflow follow-up

- 实现完成并通过评审后归档该变更：`openspec archive implement-document-chunking`。
- 归档后确认 delta 规范已合并为新的主规范 `document-chunking`。
