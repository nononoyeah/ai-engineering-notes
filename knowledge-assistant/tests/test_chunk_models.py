import pytest

from backend.modules.chunk.models import (
    Chunk,
    ChunkConfig,
    ChunkConfigError,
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
