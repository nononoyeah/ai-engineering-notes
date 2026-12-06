"""分块策略对比评测的统一指标统计。

指标对三种策略口径一致：重叠按相邻记录在全文坐标上的区间交集计算，
标题路径保留率按携带非空标题路径的记录占比计算。
"""

from backend.app.document_parser.models import DocumentContent
from backend.modules.chunk.chunker import chunk_document
from backend.modules.chunk.models import ChunkConfig
from backend.modules.chunk.validator import ChunkValidationError, validate_chunks
from strategies import ChunkRecord

NOT_APPLICABLE = "N/A（不产出可校验的溯源字段）"


def compute_metrics(
    records: list[ChunkRecord],
    traceability: str = NOT_APPLICABLE,
) -> dict:
    """对一种策略的记录列表统计六项指标。"""
    lengths = [len(record.content) for record in records]
    overlap = 0

    for previous, current in zip(records, records[1:]):
        shared = previous.end - current.start
        if shared > 0:
            overlap += shared

    count = len(records)
    retention = (
        sum(1 for record in records if record.heading_path) / count if count else 0.0
    )

    return {
        "块数量": count,
        "平均块长度": round(sum(lengths) / count, 1) if count else 0.0,
        "最大块长度": max(lengths, default=0),
        "重叠字符总量": overlap,
        "标题路径保留率": round(retention, 4),
        "来源追溯完整性": traceability,
    }


def validated_traceability(
    document: DocumentContent,
    config: ChunkConfig | None = None,
) -> str:
    """结构感知策略的来源追溯完整性：对生产分块结果执行校验。"""
    chunks = chunk_document(document, config)

    try:
        validate_chunks(chunks, config or ChunkConfig(), document)
    except ChunkValidationError as exc:
        return f"未通过：{exc}"

    return f"通过（{len(chunks)} 块全部合规）"
