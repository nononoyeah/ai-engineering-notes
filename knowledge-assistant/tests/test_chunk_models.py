import pytest

from backend.app.document_parser.models import DocumentContent, PageContent
from backend.modules.chunk.models import (
    Chunk,
    ChunkConfig,
    ChunkConfigError,
)
from backend.modules.chunk.validator import (
    ChunkValidationError,
    validate_chunks,
)


def make_page(number, text):
    return PageContent(page_number=number, text=text, cleaned_text=text)


def make_chunk(
    index,
    content,
    start_offset,
    end_offset,
    page=1,
    chunk_size=None,
    document_id="doc.pdf",
    source_file="doc.pdf",
    page_end=None,
    chunk_id=None,
):
    return Chunk(
        chunk_id=f"{document_id}::{index}" if chunk_id is None else chunk_id,
        document_id=document_id,
        content=content,
        chunk_index=index,
        source_type="pdf",
        source_file=source_file,
        page_start=page,
        page_end=page if page_end is None else page_end,
        start_offset=start_offset,
        end_offset=end_offset,
        chunk_size=len(content) if chunk_size is None else chunk_size,
    )


def test_chunk_defaults():
    chunk = Chunk(
        chunk_id="notes.md::0",
        document_id="notes.md",
        content="分块正文",
        chunk_index=0,
    )

    assert chunk.heading_path == ""
    assert chunk.source_type == ""
    assert chunk.source_file == ""
    assert chunk.page_start is None
    assert chunk.page_end is None
    assert chunk.start_offset is None
    assert chunk.end_offset is None
    assert chunk.chunk_size == 0
    assert chunk.chunking_version == "v1"


def test_chunk_assignments():
    chunk = Chunk(
        chunk_id="notes.md::3",
        document_id="notes.md",
        content="分块正文",
        chunk_index=3,
        heading_path="一级标题 > 二级标题",
        source_type="markdown",
        source_file="notes.md",
        page_start=2,
        page_end=2,
        start_offset=10,
        end_offset=598,
        chunk_size=588,
    )

    assert chunk.chunk_id == "notes.md::3"
    assert chunk.heading_path == "一级标题 > 二级标题"
    assert chunk.source_type == "markdown"
    assert chunk.page_start == 2
    assert chunk.page_end == 2
    assert chunk.start_offset == 10
    assert chunk.end_offset == 598
    assert chunk.chunk_size == 588
    assert chunk.chunking_version == "v1"


def test_chunk_config_defaults():
    config = ChunkConfig()

    assert config.chunk_size == 600
    assert config.chunk_overlap == 100
    assert config.min_chunk_size == 150
    assert config.max_chunk_size == 800


def test_chunk_config_accepts_custom_values():
    config = ChunkConfig(
        chunk_size=200,
        chunk_overlap=20,
        min_chunk_size=50,
        max_chunk_size=400,
    )

    assert config.chunk_size == 200
    assert config.chunk_overlap == 20
    assert config.min_chunk_size == 50
    assert config.max_chunk_size == 400


def test_chunk_config_rejects_min_above_max():
    with pytest.raises(ChunkConfigError, match="min_chunk_size"):
        ChunkConfig(min_chunk_size=900, max_chunk_size=800)


def test_chunk_config_rejects_size_above_max():
    with pytest.raises(ChunkConfigError, match="chunk_size"):
        ChunkConfig(chunk_size=900, max_chunk_size=800)


def test_chunk_config_rejects_min_above_size():
    with pytest.raises(ChunkConfigError, match="min_chunk_size"):
        ChunkConfig(min_chunk_size=700, chunk_size=600)


def test_chunk_config_rejects_zero_min():
    with pytest.raises(ChunkConfigError, match="min_chunk_size"):
        ChunkConfig(min_chunk_size=0)


def test_chunk_config_rejects_negative_min():
    with pytest.raises(ChunkConfigError, match="min_chunk_size"):
        ChunkConfig(min_chunk_size=-1)


def test_chunk_config_rejects_overlap_not_less_than_size():
    with pytest.raises(ChunkConfigError, match="chunk_overlap"):
        ChunkConfig(chunk_overlap=600)


def test_chunk_config_rejects_negative_overlap():
    with pytest.raises(ChunkConfigError, match="chunk_overlap"):
        ChunkConfig(chunk_overlap=-1)


def test_chunk_config_rejects_non_integer_size():
    with pytest.raises(ChunkConfigError, match="chunk_size 必须为整数"):
        ChunkConfig(chunk_size=600.5)


def test_chunk_config_rejects_non_integer_overlap():
    with pytest.raises(ChunkConfigError, match="chunk_overlap 必须为整数"):
        ChunkConfig(chunk_overlap=10.5)


def test_chunk_config_rejects_boolean_min():
    with pytest.raises(ChunkConfigError, match="min_chunk_size 必须为整数"):
        ChunkConfig(min_chunk_size=True)


def test_chunk_config_rejects_none_overlap():
    with pytest.raises(ChunkConfigError, match="chunk_overlap 必须为整数"):
        ChunkConfig(chunk_overlap=None)


def test_chunk_config_rejects_zero_max():
    with pytest.raises(ChunkConfigError, match="chunk_size"):
        ChunkConfig(max_chunk_size=0)


def make_document_for_validation(text="正" * 200):
    return DocumentContent(
        filename="doc.pdf",
        total_pages=1,
        pages=[make_page(1, text)],
        source_type="pdf",
    )


def test_validate_chunks_accepts_valid_chunks():
    text = "正" * 200
    document = make_document_for_validation(text)
    chunks = [
        make_chunk(0, text[:100], 0, 100),
        make_chunk(1, text[100:], 100, 200),
    ]

    assert validate_chunks(chunks, ChunkConfig(), document) is None


def test_validate_chunks_rejects_empty_content():
    document = make_document_for_validation()
    chunks = [make_chunk(0, "", 0, 100)]

    with pytest.raises(ChunkValidationError, match="第 0 块正文为空"):
        validate_chunks(chunks, ChunkConfig(), document)


def test_validate_chunks_rejects_size_mismatch():
    document = make_document_for_validation()
    chunks = [make_chunk(0, "正" * 100, 0, 100, chunk_size=999)]

    with pytest.raises(ChunkValidationError, match="不一致"):
        validate_chunks(chunks, ChunkConfig(), document)


def test_validate_chunks_rejects_over_limit():
    document = make_document_for_validation()
    chunks = [make_chunk(0, "正" * 900, 0, 100, chunk_size=900)]

    with pytest.raises(ChunkValidationError, match="超过大小上限"):
        validate_chunks(chunks, ChunkConfig(), document)


def test_validate_chunks_rejects_non_continuous_index():
    text = "正" * 200
    document = make_document_for_validation(text)
    chunks = [
        make_chunk(0, text[:100], 0, 100),
        make_chunk(2, text[100:], 100, 200),
    ]

    with pytest.raises(ChunkValidationError, match="序号不连续"):
        validate_chunks(chunks, ChunkConfig(), document)


def test_validate_chunks_rejects_page_out_of_range():
    document = make_document_for_validation()
    chunks = [make_chunk(0, "正" * 100, 0, 100, page=5)]

    with pytest.raises(ChunkValidationError, match="来源段范围不在文档内"):
        validate_chunks(chunks, ChunkConfig(), document)


def test_validate_chunks_rejects_invalid_offsets():
    document = make_document_for_validation()
    chunks = [make_chunk(0, "正" * 100, 150, 300)]

    with pytest.raises(ChunkValidationError, match="偏移量区间无效"):
        validate_chunks(chunks, ChunkConfig(), document)


def test_validate_chunks_rejects_reversed_offsets():
    document = make_document_for_validation()
    chunks = [make_chunk(0, "正" * 100, 150, 50)]

    with pytest.raises(ChunkValidationError, match="偏移量区间无效"):
        validate_chunks(chunks, ChunkConfig(), document)


def test_validate_chunks_rejects_content_mismatch():
    document = make_document_for_validation()
    chunks = [make_chunk(0, "乙" * 100, 0, 100)]

    with pytest.raises(ChunkValidationError, match="正文与来源文本切片不一致"):
        validate_chunks(chunks, ChunkConfig(), document)


def test_validate_chunks_rejects_document_id_mismatch():
    document = make_document_for_validation()
    chunks = [make_chunk(0, "正" * 100, 0, 100, document_id="other.pdf")]

    with pytest.raises(ChunkValidationError, match="document_id 与来源文档不一致"):
        validate_chunks(chunks, ChunkConfig(), document)


def test_validate_chunks_rejects_source_file_mismatch():
    document = make_document_for_validation()
    chunks = [make_chunk(0, "正" * 100, 0, 100, source_file="other.pdf")]

    with pytest.raises(ChunkValidationError, match="source_file 与来源文档不一致"):
        validate_chunks(chunks, ChunkConfig(), document)


def test_validate_chunks_rejects_cross_page_range():
    document = DocumentContent(
        filename="doc.pdf",
        total_pages=2,
        pages=[make_page(1, "正" * 200), make_page(2, "正" * 200)],
        source_type="pdf",
    )
    chunks = [make_chunk(0, "正" * 100, 0, 100, page_end=2)]

    with pytest.raises(ChunkValidationError, match="不支持跨段"):
        validate_chunks(chunks, ChunkConfig(), document)


def test_validate_chunks_rejects_wrong_chunk_id():
    document = make_document_for_validation()
    chunks = [make_chunk(0, "正" * 100, 0, 100, chunk_id="wrong-id")]

    with pytest.raises(ChunkValidationError, match="chunk_id 不符合"):
        validate_chunks(chunks, ChunkConfig(), document)
