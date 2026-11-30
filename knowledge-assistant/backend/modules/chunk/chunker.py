import re

from backend.app.document_parser.models import DocumentContent, PageContent
from backend.modules.chunk.models import Chunk, ChunkConfig

_SENTENCE_RE = re.compile(r'[^。！？；!?;]*[。！？；!?;]+[」』））”]*\s*')


class ChunkingError(Exception):
    """文档分块失败。"""


def chunk_document(
    document: DocumentContent,
    config: ChunkConfig | None = None,
) -> list[Chunk]:
    """
    将文档解析结果分块为知识块列表。

    每个块只来自一个来源段（PDF 页 / Markdown 节），段与段之间不合并；
    段内按自然段、句子、长度的顺序递归收紧切分粒度，相邻块保留 Overlap。
    空白段和只有标题行的节不产生块，块序号在整份文档内从 0 连续递增。
    同一解析结果在相同配置下重复分块，输出完全一致。

    Args:
        document: 文档解析结果（PDF 或 Markdown）。
        config: 分块配置，缺省时使用默认配置。

    Returns:
        按原文顺序排列的块列表。

    Raises:
        ChunkingError: 解析结果没有任何可分块内容。
    """
    if config is None:
        config = ChunkConfig()

    # shortcut: document_id 暂用文件名，同名文件会冲突，接入文档管理模块后替换
    document_id = document.filename
    chunks: list[Chunk] = []

    for page in document.pages:
        for start, end in _chunk_page(page, config):
            chunks.append(
                Chunk(
                    chunk_id=f"{document_id}::{len(chunks)}",
                    document_id=document_id,
                    content=page.cleaned_text[start:end],
                    chunk_index=len(chunks),
                    heading_path=page.heading_path,
                    source_type=document.source_type,
                    source_file=document.filename,
                    page_start=page.page_number,
                    page_end=page.page_number,
                    start_offset=start,
                    end_offset=end,
                    chunk_size=end - start,
                )
            )

    if not chunks:
        raise ChunkingError(f"文档没有可分块内容：{document.filename}")

    return chunks


def _chunk_page(page: PageContent, config: ChunkConfig) -> list[tuple[int, int]]:
    """对单个来源段分块，返回段内字符区间列表。"""
    text = page.cleaned_text

    if not text.strip():
        return []
    if _is_heading_only(page):
        return []
    if len(text) <= config.chunk_size:
        return [(0, len(text))]

    return _apply_overlap(_pack_units(_split_units(text, config), config), config)


def _is_heading_only(page: PageContent) -> bool:
    """判断 Markdown 节是否只有标题行而没有正文。"""
    if page.heading_level <= 0:
        return False

    parts = page.cleaned_text.split("\n", 1)
    return len(parts) == 1 or not parts[1].strip()


def _split_units(text: str, config: ChunkConfig) -> list[tuple[int, int]]:
    """把超长段拆为打包单元：短自然段原样保留，超长段拆句，超长句硬切。"""
    units: list[tuple[int, int]] = []

    for start, end in _split_paragraphs(text):
        if end - start <= config.chunk_size:
            units.append((start, end))
            continue

        for sentence_start, sentence_end in _split_sentences(text, start, end):
            if sentence_end - sentence_start > config.max_chunk_size:
                units.extend(_hard_cut(sentence_start, sentence_end, config))
            else:
                units.append((sentence_start, sentence_end))

    return units


def _split_paragraphs(text: str) -> list[tuple[int, int]]:
    """按空行切自然段，返回段在段内文本中的字符区间。"""
    spans: list[tuple[int, int]] = []
    offset = 0

    for piece in text.split("\n\n"):
        end = offset + len(piece)
        if piece:
            spans.append((offset, end))
        offset = end + 2

    return spans


def _split_sentences(
    text: str,
    start: int,
    end: int,
) -> list[tuple[int, int]]:
    """在自然段区间内按句末标点切句，区间连续覆盖整个自然段。"""
    spans: list[tuple[int, int]] = []

    for match in _SENTENCE_RE.finditer(text, start, end):
        spans.append((match.start(), match.end()))

    if not spans or spans[-1][1] < end:
        spans.append((spans[-1][1] if spans else start, end))

    return spans


def _hard_cut(start: int, end: int, config: ChunkConfig) -> list[tuple[int, int]]:
    """超长句按目标块大小硬切。"""
    spans: list[tuple[int, int]] = []
    position = start

    while position < end:
        piece_end = min(position + config.chunk_size, end)
        spans.append((position, piece_end))
        position = piece_end

    return spans


def _pack_units(
    units: list[tuple[int, int]],
    config: ChunkConfig,
) -> list[tuple[int, int]]:
    """贪心打包相邻单元至不超过目标块大小，末尾短残余并入前块。"""
    packed: list[tuple[int, int]] = []
    current_start, current_end = units[0]

    for start, end in units[1:]:
        if end - current_start <= config.chunk_size:
            current_end = end
        else:
            packed.append((current_start, current_end))
            current_start, current_end = start, end

    packed.append((current_start, current_end))

    if len(packed) >= 2:
        last_start, last_end = packed[-1]
        prev_start, _ = packed[-2]
        if (last_end - last_start) < config.min_chunk_size and (
            last_end - prev_start
        ) <= config.max_chunk_size:
            packed[-2] = (prev_start, last_end)
            packed.pop()

    return packed


def _apply_overlap(
    packed: list[tuple[int, int]],
    config: ChunkConfig,
) -> list[tuple[int, int]]:
    """后块开头拼接前块结尾的 Overlap 切片，拼接后不超过上限。"""
    spans = [packed[0]]

    for start, end in packed[1:]:
        prefix = min(
            config.chunk_overlap,
            config.max_chunk_size - (end - start),
            start,
        )
        spans.append((start - prefix, end))

    return spans
