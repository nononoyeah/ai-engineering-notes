# 分块评测样例

## 第一章 分块概念

检索增强生成系统需要把长文档拆分成可以独立检索的知识单元，文档分块是这条链路的第一步，它直接决定了后续向量化和召回的粒度。

### 什么是分块

分块把一份完整文档切分为若干文本块，每个块独立参与向量化，块的正文作为向量化模型的输入，块的元数据用于检索后的溯源与引用。

块的大小存在天然权衡：块过大时语义被稀释，向量的区分度随之下降；块过小时上下文不足，单个块难以独立支撑一个完整的回答。

### 为什么需要分块

向量化模型的输入长度有限，超出窗口的内容会被静默截断，整篇文档直接向量化必然丢失信息，分块让每个向量都对应一个大小可控的语义单元。

不同结构的文档需要不同的切分方式：纯段落文档可以按自然段切分，带标题的技术文档则应该优先在标题和段落边界落刀，避免从句子中间截断。

## 第二章 超长段落演示

本章节提供一个超过七百字的自然段，用于观察超长内容在不同分块策略下的处理方式。检索增强生成系统的整体质量取决于链路中最薄弱的一环，而分块策略恰恰是这条链路中最容易被忽视的基础环节。一份几百页的技术文档会先被解析成带页码和标题路径的结构化文本，然后按照某种规则切分成大量知识块。每个知识块独立经过向量化模型编码成一个固定维度的向量，检索时用户的问题也以同样的方式编码。系统在向量空间中找出与问题最接近的若干知识块，把它们拼接进提示词交给生成模型，由模型组织出最终答案。在这条流水线里，块的边界决定了向量所代表的语义范围，块太大则语义稀释，块太小则上下文缺失。相邻块之间的重叠可以缓解边界处的信息丢失，但重叠过大又会引入重复内容，增加存储与检索成本。固定长度切分实现简单且行为可预测，却常常把完整的句子和段落拦腰截断，让向量携带残缺的语义。结构感知切分优先在标题、自然段和句子边界落刀，只在极端超长的句子上才退化为长度硬切。标题路径随块保留，检索命中后可以把答案定位到具体章节，这种可追溯性对引用展示至关重要。评测时通常先观察纯分块层面的形态指标，包括块的数量、长度分布和重叠占比，再进入向量化和检索质量的评估。这些形态指标虽然不能直接证明检索效果的好坏，却能提前暴露截断、碎片化和上下文丢失等结构性问题。例如平均块长度明显低于目标值，往往意味着大量短段落被切成了碎片，后续需要通过合并策略修正。又如最大块长度逼近模型输入上限，说明某些超长内容没有被合理拆分，向量化时可能被静默截断。因此分块方案的选择不应该凭感觉，而应该在同一份文档上对照不同策略的块形态，再结合检索效果做最终决定。在这套流程之外，分块还直接影响知识库的更新成本，块边界稳定意味着文档再入库时可以增量替换，而边界漂移会导致大量向量失效重建。因此工程上通常把分块版本号写入块的元数据，算法或参数变更时递增版本，让新旧数据可以共存与对比。这次对比评测的意义正在于此，把三种策略放在同一份文档上，用同一套指标衡量，得到可复现的形态结论。至于哪种形态最终带来更好的检索质量，需要等向量化和召回评测完成后再回头验证。

## 第三章 代码与表格

### 代码示例

下面的代码演示了一个简化版的配置加载器与流水线常量，用于观察代码块在不同策略下是否被完整保留。

```python
class ChunkConfigLoader:
    """从 JSON 文件读取分块配置并校验参数"""

    DEFAULTS = {
        "chunk_size": 600,
        "chunk_overlap": 100,
        "min_chunk_size": 150,
        "max_chunk_size": 800,
    }

    def __init__(self, path):
        self.path = path
        self.values = dict(self.DEFAULTS)

    def load(self):
        with open(self.path, "r", encoding="utf-8") as file:
            data = json.load(file)
        for key in self.DEFAULTS:
            if key in data:
                self.values[key] = data[key]
        self.validate()
        return self.values

    def validate(self):
        size = self.values["chunk_size"]
        overlap = self.values["chunk_overlap"]
        minimum = self.values["min_chunk_size"]
        maximum = self.values["max_chunk_size"]
        if not 0 < minimum <= size <= maximum:
            raise ValueError("invalid size constraints")
        if not 0 <= overlap < size:
            raise ValueError("invalid overlap")

    def describe(self):
        return "ChunkConfigLoader({})".format(self.path)


DEFAULT_PIPELINE = [
    {"name": "parse", "handler": "document_parser.pipeline.process_document", "retries": 1, "timeout": 30},
    {"name": "chunk", "handler": "modules.chunk.chunker.chunk_document", "retries": 0, "timeout": 60},
    {"name": "embed", "handler": "modules.embedding.embedder.embed_chunks", "retries": 3, "timeout": 120},
    {"name": "store", "handler": "modules.storage.writer.write_vectors", "retries": 2, "timeout": 90},
    {"name": "retrieve", "handler": "modules.retrieval.searcher.search", "retries": 2, "timeout": 45},
    {"name": "answer", "handler": "modules.chat.composer.compose_answer", "retries": 1, "timeout": 60},
    {"name": "cleanup", "handler": "modules.storage.maintainer.prune_expired", "retries": 1, "timeout": 15},
    {"name": "index", "handler": "modules.storage.writer.build_index", "retries": 2, "timeout": 75},
    {"name": "audit", "handler": "modules.storage.auditor.scan_orphans", "retries": 1, "timeout": 20},
    {"name": "report", "handler": "modules.chat.reporter.summarize_run", "retries": 1, "timeout": 25},
]
```

代码块末尾的字典常量连续超过八百字符且没有空行分隔，用于观察长度硬切是否会切进代码内部。

### 参数表格

下表汇总了本评测涉及的分块参数与含义。

| 参数 | 默认值 | 单位 | 说明 |
| --- | --- | --- | --- |
| chunk_size | 600 | 字符 | 目标块大小，打包与硬切的基准 |
| chunk_overlap | 100 | 字符 | 相邻块重叠，缓解边界信息丢失 |
| min_chunk_size | 150 | 字符 | 块大小软下限，短残余并回的阈值 |
| max_chunk_size | 800 | 字符 | 块大小硬上限，任何块不得超过 |
| size_unit | 字符 | - | 当前按字符计数，Token 校验待接入 |
| strategy | structure_aware | - | 生产默认策略 |

表格行数有限，本节总长不超过目标块大小，用于对照观察表格是否能整块保留。
