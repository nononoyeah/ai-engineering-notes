# Tasks

## 1. 评测样例与策略

- [x] 1.1 新增 `tests/chunk_evaluation/fixtures/evaluation_sample.md`：包含总标题、三个章节、多级标题、多个自然段、一个 700 字以上的超长段落（含句末标点）、Python 代码块和 Markdown 表格，全文清洗后总长超过 2000 字符；通过在项目根目录用 `extract_markdown_content()` 解析并检查节数、标题路径和各节清洗后长度，验证样例要素覆盖符合预期。
- [x] 1.2 新增 `tests/chunk_evaluation/strategies.py`：定义统一记录 `ChunkRecord`（content、length、heading_path、source 描述）和三策略函数——`baseline_chunks(document)` 把各节清洗文本以 `\n\n` 连接为单一记录；`fixed_size_chunks(document, chunk_size, overlap)` 对同一全文滑窗切分、后块含前块结尾至多 overlap 字符；`structure_aware_chunks(document, config)` 调用 `chunk_document()` 并转换为记录；通过从项目根目录导入执行三种策略并检查块数量、顺序与长度上限（fixed_size 各块 ≤ chunk_size、structure_aware 通过 `validate_chunks()`），验证三策略行为符合设计。

## 2. 指标与报告

- [x] 2.1 新增 `tests/chunk_evaluation/metrics.py`：对每种策略的记录列表统计块数量、平均块长度、最大块长度、重叠字符总量、标题路径保留率、来源追溯完整性（结构感知策略调用 `validate_chunks()` 计算，其余标 N/A）；通过在项目根目录对各策略结果调用统计函数并人工核对样例上的数值（块数量、总长与全文长度一致），验证指标计算正确。
- [x] 2.2 新增 `tests/chunk_evaluation/run_evaluation.py`：解析样例、运行三策略（fixed_size 使用与结构感知相同的 600/100 参数）、统计指标、写 `output/chunk_evaluation.json` 和 `output/chunk_evaluation.md`，Markdown 包含对比表、人工评估留位行、各策略块内容摘要（含超长段、代码块、表格所在块）和三条已知限制；通过执行 `python tests/chunk_evaluation/run_evaluation.py` 两次并对比两次报告内容一致，验证评测可复现且两种格式数值一致。
- [x] 2.3 新增 `tests/chunk_evaluation/README.md`：说明评测目的、三策略定义、指标口径、运行方式和报告位置；通过按 README 记录的命令实际运行一次验证说明与实际行为一致。

## 3. PDF 真实文档评测

- [x] 3.1 参数化 `run_evaluation.py`：无参数保持 Markdown 模式，行为与报告文件名不变；新增 `--pdf <路径>` 模式（调用 `extract_pdf_content()`、报告输出 `chunk_evaluation_pdf.json/.md`、块明细按确定性等距规则抽样 12 块、表格后说明 PDF 标题路径保留率为 0 的原因），`strategies.py` 的来源单位词按来源类型显示"节/页"；通过重跑 Markdown 模式比对报告与参数化前完全一致、PDF 模式连续运行两次报告一致，验证两种模式行为符合设计。
- [x] 3.2 用真实技术书（423 页）执行 PDF 评测并产出报告；通过核对指标数值合理（块数量与页数同量级、结构感知覆盖不变式成立、`validate_chunks()` 全部合规）验证报告可信，抽样块供人工评估跨页切断与排版噪声。

## 4. 结论与冻结

- [x] 4.1 执行 Markdown 与 PDF 两种评测并在报告中确认全部指标与人工评估留位：将段落/句子完整性、代码块/表格完整性两项的初步观察（含代码块是否被硬切、表格是否被截断、PDF 跨页切断与页码溯源）整理为对比结论供确认；通过核对 `output/chunk_evaluation.md` 与 `output/chunk_evaluation_pdf.md` 内容完整、限制说明齐全，验证报告可作为冻结 Chunking v1 的依据。

## Workflow follow-up

- 评测完成、结论确认后归档该变更：`openspec archive implement-chunking-evaluation`。
- 归档后确认 delta 规范已合并为新的主规范 `chunking-evaluation`。
- 冻结 Chunking v1，下一变更进入 Embedding 模块。
