# Proposal

## Why

Chunking v1（结构感知分块）已实现并通过两轮评审，但"结构感知分块是否比其他分块方式更合适"尚未验证：缺少整文档 Baseline 和固定长度两种对照方案，也没有统一的统计口径。在冻结 Chunking v1、进入 Embedding 之前，需要一次只针对分块本身的对比验证，避免在没有真实检索数据前盲目调参。

本次验证只比分块，不把 Embedding 和检索效果混入。

## What Changes

- 新增 `tests/chunk_evaluation/` 评测目录，包含三种共用同一份 Markdown 解析结果的分块策略：
  - **baseline**：整份文档作为一个整体，不分块。
  - **fixed_size**：按固定字符长度滑窗切分，可配置块大小和 Overlap，作为对照组。
  - **structure_aware**：直接调用现有 `chunk_document()`。
- 新增评测样例 `fixtures/evaluation_sample.md`：多级标题、多个章节、普通自然段、超长段落、代码块和 Markdown 表格。
- 新增 `metrics.py` 统一统计：块数量、平均长度、最大长度、Overlap 字符总量、标题路径保留率、来源追溯完整性。
- 新增 `run_evaluation.py`：从项目根目录运行，输出统一的 JSON 和 Markdown 对比报告到 `output/`；段落/句子完整性、代码块/表格完整性两个人工评估项在报告中留位并附块内容供人工检查。
- 报告如实记录已知限制：按字符计数、代码块与表格无感知切分、PDF 软换行不重组。
- 新增 PDF 真实文档评测：入口支持 `--pdf <路径>` 模式，用一本真实技术书（423 页）重复同一对比，报告输出到 `output/chunk_evaluation_pdf.json` 与 `.md`；全书块数过多，块明细采用确定性均匀抽样；PDF 模式重点观察跨页切断、页码溯源和排版噪声。

本次不涉及：

- Embedding 与检索质量对比（等有真实检索数据后评估）。
- 代码块/表格感知的切分算法（本轮只观察和记录破坏情况）。
- Chunking v1 算法或参数调整（验证后冻结，不在本轮改）。
- PDF 解析侧的改动（页眉页脚剔除、跨页段落重组——评测只观察并记录，不修复）。
- `backend/modules/chunk/` 的任何改动。

## Capabilities

### New Capabilities

- `chunking-evaluation`: 在同一份文档解析结果上对比多种分块策略，统一统计指标并输出对比报告。

### Modified Capabilities

无。`document-chunking` 与 `document-parsing` 的现有要求不受影响。

## Impact

- **Backend**：`backend/modules/chunk/` 零改动；评测代码全部在 `tests/chunk_evaluation/`。
- **Tests**：`tests/chunk_evaluation/` 下的文件不使用 `test_` 前缀，pytest 不收集；现有 124 个测试不受影响。
- **Dependencies**：无新增依赖。
- **File Output**：Markdown 模式报告写入 `output/chunk_evaluation.json` 与 `output/chunk_evaluation.md`，PDF 模式写入 `output/chunk_evaluation_pdf.json` 与 `.md`，均不提交到 Git；PDF 样例路径通过命令行传入本机真实书籍路径，路径本身不入库。
- **Privacy**：PDF 评测样例为真实出版物，报告中含原文抽样片段，仅保存在本机 `output/` 目录。
