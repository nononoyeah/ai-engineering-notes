"""分块策略对比评测的三种策略：整文档 Baseline、固定长度和结构感知。

三策略共用同一份文档解析结果（Markdown 或 PDF）：各段清洗后文本以空行
连接为全文，baseline 和 fixed_size 在全文上工作，structure_aware 调用
生产分块器。记录统一为 ChunkRecord，start / end 是全文坐标，便于指标口径一致。
"""

from dataclasses import dataclass

from backend.app.document_parser.models import DocumentContent
from backend.modules.chunk.chunker import chunk_document
from backend.modules.chunk.models import ChunkConfig


@dataclass
class ChunkRecord:
    """三种策略统一的块记录。"""

    content: str
    heading_path: str
    source: str
    start: int
    end: int

    @property
    def length(self) -> int:
        return len(self.content)


def build_full_text(document: DocumentContent) -> tuple[str, dict[int, int]]:
    """各节清洗后文本以空行连接为全文，返回全文和节序号到全局偏移的映射。"""
    parts: list[str] = []
    offsets: dict[int, int] = {}
    position = 0

    for page in document.pages:
        offsets[page.page_number] = position
        parts.append(page.cleaned_text)
        position += len(page.cleaned_text) + 2

    return "\n\n".join(parts), offsets


def baseline_chunks(document: DocumentContent) -> list[ChunkRecord]:
    """整文档 Baseline：全文作为单一整体，不分块。"""
    full, _ = build_full_text(document)

    return [
        ChunkRecord(
            content=full,
            heading_path="",
            source="整篇",
            start=0,
            end=len(full),
        )
    ]


def fixed_size_chunks(
    document: DocumentContent,
    chunk_size: int = 600,
    chunk_overlap: int = 100,
) -> list[ChunkRecord]:
    """固定长度切分：按 chunk_size 滑窗，后块含前块结尾至多 chunk_overlap 字符。"""
    if not 0 <= chunk_overlap < chunk_size:
        raise ValueError(
            f"参数必须满足 0 <= chunk_overlap < chunk_size："
            f"{chunk_overlap}/{chunk_size}"
        )

    full, _ = build_full_text(document)
    records: list[ChunkRecord] = []
    start = 0

    while start < len(full):
        end = min(start + chunk_size, len(full))
        records.append(
            ChunkRecord(
                content=full[start:end],
                heading_path="",
                source="整篇",
                start=start,
                end=end,
            )
        )
        if end == len(full):
            break
        start += chunk_size - chunk_overlap

    return records


def structure_aware_chunks(
    document: DocumentContent,
    config: ChunkConfig | None = None,
) -> list[ChunkRecord]:
    """结构感知切分：调用生产分块器 chunk_document() 并转换为统一记录。"""
    full, offsets = build_full_text(document)
    unit = "节" if document.source_type == "markdown" else "页"
    records: list[ChunkRecord] = []

    for chunk in chunk_document(document, config):
        base = offsets[chunk.page_start]
        records.append(
            ChunkRecord(
                content=chunk.content,
                heading_path=chunk.heading_path,
                source=f"第 {chunk.page_start} {unit}",
                start=base + chunk.start_offset,
                end=base + chunk.end_offset,
            )
        )

    return records
