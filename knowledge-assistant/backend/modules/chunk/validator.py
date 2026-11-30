from backend.app.document_parser.models import DocumentContent
from backend.modules.chunk.models import Chunk, ChunkConfig


class ChunkValidationError(Exception):
    """分块结果不符合校验规则。"""


def validate_chunks(
    chunks: list[Chunk],
    config: ChunkConfig,
    document: DocumentContent,
) -> None:
    """
    校验分块结果，全部合规时返回 None，违规抛出 ChunkValidationError。

    逐块检查：正文非空、chunk_size 与正文长度一致且不超过上限、
    块序号从 0 连续、来源段范围在文档段范围内、
    偏移量在来源段清洗后文本长度内且区间有效。

    Args:
        chunks: 待校验的块列表。
        config: 生成这些块所用的分块配置。
        document: 块的来源文档解析结果。

    Raises:
        ChunkValidationError: 存在违规块，错误信息指明块序号与违规项。
    """
    pages = {page.page_number: page for page in document.pages}

    for position, chunk in enumerate(chunks):
        label = f"第 {chunk.chunk_index} 块"

        if not chunk.content:
            raise ChunkValidationError(f"{label}正文为空")

        if chunk.chunk_size != len(chunk.content):
            raise ChunkValidationError(
                f"{label}chunk_size（{chunk.chunk_size}）"
                f"与正文长度（{len(chunk.content)}）不一致"
            )

        if chunk.chunk_size > config.max_chunk_size:
            raise ChunkValidationError(
                f"{label}超过大小上限：{chunk.chunk_size} > {config.max_chunk_size}"
            )

        if chunk.chunk_index != position:
            raise ChunkValidationError(
                f"第 {position} 块序号不连续：期望 {position}，"
                f"实际 {chunk.chunk_index}"
            )

        if chunk.page_start not in pages or chunk.page_end not in pages:
            raise ChunkValidationError(
                f"{label}来源段范围不在文档内："
                f"{chunk.page_start}-{chunk.page_end}"
            )

        page = pages[chunk.page_start]
        if not 0 <= chunk.start_offset < chunk.end_offset <= len(page.cleaned_text):
            raise ChunkValidationError(
                f"{label}偏移量区间无效：{chunk.start_offset}-{chunk.end_offset}"
            )

    return None
