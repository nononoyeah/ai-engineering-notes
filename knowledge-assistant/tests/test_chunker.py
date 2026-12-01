import pytest

import pymupdf

from backend.app.document_parser.markdown_parser import extract_markdown_content
from backend.app.document_parser.models import DocumentContent, PageContent
from backend.app.document_parser.pdf_parser import extract_pdf_content
from backend.modules.chunk.chunker import ChunkingError, chunk_document
from backend.modules.chunk.models import ChunkConfig
from backend.modules.chunk.validator import validate_chunks


def make_page(number, text, heading_path="", heading_level=0):
    return PageContent(
        page_number=number,
        text=text,
        cleaned_text=text,
        heading_path=heading_path,
        heading_level=heading_level,
    )


def make_document(pages, filename="doc.pdf", source_type="pdf"):
    return DocumentContent(
        filename=filename,
        total_pages=len(pages),
        pages=pages,
        source_type=source_type,
    )


def make_sentence(length, body="字"):
    return body * (length - 1) + "。"


def assert_chunks_valid(chunks, document, config=None):
    if config is None:
        config = ChunkConfig()

    pages = {page.page_number: page for page in document.pages}

    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))

    for chunk in chunks:
        page = pages[chunk.page_start]
        assert 0 <= chunk.start_offset < chunk.end_offset <= len(page.cleaned_text)
        assert chunk.content == page.cleaned_text[chunk.start_offset:chunk.end_offset]
        assert chunk.chunk_size == len(chunk.content)
        assert chunk.chunk_id == f"{chunk.document_id}::{chunk.chunk_index}"
        assert chunk.chunk_size <= config.max_chunk_size

    validate_chunks(chunks, config, document)


def test_chunk_document_rejects_empty_document():
    document = make_document([])

    with pytest.raises(ChunkingError, match="没有可分块内容"):
        chunk_document(document)


def test_chunk_document_rejects_all_blank_pages():
    document = make_document([make_page(1, ""), make_page(2, "")])

    with pytest.raises(ChunkingError, match="没有可分块内容"):
        chunk_document(document)


def test_chunk_document_outputs_single_chunk_for_short_section():
    document = make_document([make_page(1, "正" * 100)])

    chunks = chunk_document(document)

    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.content == "正" * 100
    assert chunk.chunk_index == 0
    assert chunk.chunk_id == "doc.pdf::0"
    assert chunk.document_id == "doc.pdf"
    assert chunk.source_file == "doc.pdf"
    assert chunk.source_type == "pdf"
    assert chunk.heading_path == ""
    assert chunk.page_start == 1
    assert chunk.page_end == 1
    assert chunk.start_offset == 0
    assert chunk.end_offset == 100
    assert chunk.chunk_size == 100
    assert chunk.chunking_version == "v1"
    assert_chunks_valid(chunks, document)


def test_chunk_document_keeps_short_sections_separate():
    document = make_document(
        [
            make_page(1, "甲" * 50),
            make_page(2, "乙" * 50),
            make_page(3, "丙" * 50),
        ]
    )

    chunks = chunk_document(document)

    assert [chunk.content for chunk in chunks] == [
        "甲" * 50,
        "乙" * 50,
        "丙" * 50,
    ]
    assert [chunk.page_start for chunk in chunks] == [1, 2, 3]
    assert [chunk.chunk_index for chunk in chunks] == [0, 1, 2]
    assert chunks[2].chunk_id == "doc.pdf::2"
    assert_chunks_valid(chunks, document)


def test_chunk_document_preserves_markdown_heading_path():
    document = make_document(
        [make_page(1, "## 甲\n\n内容。", "总标题 > 甲", 2)],
        filename="notes.md",
        source_type="markdown",
    )

    chunks = chunk_document(document)

    assert len(chunks) == 1
    assert chunks[0].heading_path == "总标题 > 甲"
    assert chunks[0].source_type == "markdown"
    assert chunks[0].document_id == "notes.md"
    assert_chunks_valid(chunks, document)


def test_chunk_document_splits_at_paragraph_boundaries():
    text = "甲" * 300 + "\n\n" + "乙" * 300
    document = make_document([make_page(1, text)])

    chunks = chunk_document(document)

    assert len(chunks) == 2
    assert chunks[0].content == "甲" * 300
    assert chunks[0].start_offset == 0
    assert chunks[0].end_offset == 300
    assert chunks[1].content == "甲" * 98 + "\n\n" + "乙" * 300
    assert chunks[1].start_offset == 202
    assert chunks[1].end_offset == 602
    assert chunks[1].content[:98] == chunks[0].content[-98:]
    assert chunks[1].content[98:100] == "\n\n"
    assert_chunks_valid(chunks, document)


def test_chunk_document_merges_short_pieces_in_section():
    text = "甲" * 60 + "\n\n" + "乙" * 70 + "\n\n" + "丙" * 80
    document = make_document([make_page(1, text)])
    config = ChunkConfig(
        chunk_size=200,
        chunk_overlap=20,
        min_chunk_size=100,
        max_chunk_size=300,
    )

    chunks = chunk_document(document, config)

    assert len(chunks) == 1
    assert chunks[0].content == text
    assert chunks[0].chunk_size == len(text)
    assert chunks[0].chunk_size > config.chunk_size
    assert chunks[0].chunk_size <= config.max_chunk_size
    assert_chunks_valid(chunks, document, config)


def test_chunk_document_merges_small_tail_into_previous_chunk():
    text = "甲" * 570 + "\n\n" + "乙" * 40
    document = make_document([make_page(1, text)])

    chunks = chunk_document(document)

    assert len(chunks) == 1
    assert chunks[0].content == text
    assert chunks[0].chunk_size == 612
    assert chunks[0].chunk_size <= 800
    assert_chunks_valid(chunks, document)


def test_chunk_document_splits_long_paragraph_by_sentence():
    text = make_sentence(100) * 9
    document = make_document([make_page(1, text)])

    chunks = chunk_document(document)

    assert len(chunks) == 2
    assert chunks[0].content == text[:600]
    assert text[599] == "。"
    assert chunks[1].content == text[500:900]
    assert chunks[1].content[:100] == chunks[0].content[-100:]
    assert_chunks_valid(chunks, document)


def test_chunk_document_hard_cuts_overlong_sentence():
    text = "字" * 900
    document = make_document([make_page(1, text)])

    chunks = chunk_document(document)

    assert len(chunks) == 2
    assert chunks[0].content == "字" * 600
    assert chunks[1].content == "字" * 400
    assert chunks[1].start_offset == 500
    assert chunks[1].end_offset == 900
    assert_chunks_valid(chunks, document)


def test_chunk_document_skips_blank_page():
    document = make_document([make_page(1, ""), make_page(2, "正" * 100)])

    chunks = chunk_document(document)

    assert len(chunks) == 1
    assert chunks[0].page_start == 2
    assert chunks[0].chunk_index == 0
    assert chunks[0].content == "正" * 100
    assert_chunks_valid(chunks, document)


def test_chunk_document_skips_heading_only_section():
    document = make_document(
        [
            make_page(1, "# 一级标题", "一级标题", 1),
            make_page(2, "## 二级标题\n\n正文内容。", "一级标题 > 二级标题", 2),
        ],
        filename="notes.md",
        source_type="markdown",
    )

    chunks = chunk_document(document)

    assert len(chunks) == 1
    assert chunks[0].page_start == 2
    assert chunks[0].chunk_index == 0
    assert chunks[0].heading_path == "一级标题 > 二级标题"
    assert chunks[0].content == "## 二级标题\n\n正文内容。"
    assert_chunks_valid(chunks, document)


def test_chunk_document_skips_heading_only_section_with_trailing_blank_lines():
    document = make_document(
        [
            make_page(1, "# 一级标题\n\n\n  \n", "一级标题", 1),
            make_page(2, "## 二级标题\n\n正文内容。", "一级标题 > 二级标题", 2),
        ],
        filename="notes.md",
        source_type="markdown",
    )

    chunks = chunk_document(document)

    assert len(chunks) == 1
    assert chunks[0].page_start == 2
    assert chunks[0].content == "## 二级标题\n\n正文内容。"
    assert_chunks_valid(chunks, document)


def test_chunk_document_skips_heading_only_section_with_leading_blank_lines():
    document = make_document(
        [
            make_page(1, "\n\n# 一级标题", "一级标题", 1),
            make_page(2, "## 二级标题\n\n正文内容。", "一级标题 > 二级标题", 2),
        ],
        filename="notes.md",
        source_type="markdown",
    )

    chunks = chunk_document(document)

    assert len(chunks) == 1
    assert chunks[0].page_start == 2
    assert_chunks_valid(chunks, document)


def test_chunk_document_keeps_section_with_content_right_after_heading():
    document = make_document(
        [make_page(1, "## 二级标题\n正文紧跟标题。", "一级标题 > 二级标题", 2)],
        filename="notes.md",
        source_type="markdown",
    )

    chunks = chunk_document(document)

    assert len(chunks) == 1
    assert chunks[0].content == "## 二级标题\n正文紧跟标题。"
    assert_chunks_valid(chunks, document)


def test_chunk_document_no_overlap_when_configured_zero():
    text = make_sentence(100) * 9
    document = make_document([make_page(1, text)])

    chunks = chunk_document(document, ChunkConfig(chunk_overlap=0))

    assert len(chunks) == 2
    assert chunks[0].content == text[:600]
    assert chunks[0].end_offset == 600
    assert chunks[1].content == text[600:900]
    assert chunks[1].start_offset == 600
    assert_chunks_valid(chunks, document)


def test_chunk_document_overlap_capped_at_section_start():
    text = "甲" * 60 + "\n\n" + "乙" * 150
    document = make_document([make_page(1, text)])
    config = ChunkConfig(
        chunk_size=200,
        chunk_overlap=150,
        min_chunk_size=30,
        max_chunk_size=400,
    )

    chunks = chunk_document(document, config)

    assert len(chunks) == 2
    assert chunks[0].content == "甲" * 60
    assert chunks[1].start_offset == 0
    assert chunks[1].content == text
    assert chunks[1].content.startswith(chunks[0].content)
    assert_chunks_valid(chunks, document, config)


def test_chunk_document_overlap_capped_by_max_size():
    text = "甲" * 750 + "\n\n" + "乙" * 750
    document = make_document([make_page(1, text)])

    chunks = chunk_document(document)

    assert len(chunks) == 2
    assert chunks[0].chunk_size == 750
    assert chunks[1].start_offset == 702
    assert chunks[1].chunk_size == 800
    assert chunks[1].content == text[702:]
    assert_chunks_valid(chunks, document)


def test_chunk_document_no_overlap_across_sections():
    document = make_document([make_page(1, "甲" * 900), make_page(2, "乙" * 100)])

    chunks = chunk_document(document)

    assert len(chunks) == 3
    assert [chunk.page_start for chunk in chunks] == [1, 1, 2]
    assert chunks[1].content == "甲" * 400
    assert chunks[2].start_offset == 0
    assert chunks[2].content == "乙" * 100
    assert "甲" not in chunks[2].content
    assert_chunks_valid(chunks, document)


def test_chunk_document_is_deterministic():
    document = make_document(
        [
            make_page(1, ""),
            make_page(2, "短" * 100),
            make_page(3, make_sentence(100) * 9),
            make_page(4, "# 只有标题", "只有标题", 1),
        ],
        filename="notes.md",
        source_type="markdown",
    )

    first = chunk_document(document)
    second = chunk_document(document)

    assert len(first) >= 3
    assert first == second


def test_chunk_document_end_to_end_with_markdown(tmp_path):
    md_path = tmp_path / "notes.md"
    md_path.write_text(
        "# 一级标题\n\n"
        "## 小节甲\n\n"
        "甲的内容。\n\n"
        "## 小节乙\n\n"
        "乙的内容。\n\n"
        "更多内容。\n",
        encoding="utf-8",
    )

    document = extract_markdown_content(md_path)
    chunks = chunk_document(document)

    assert [chunk.page_start for chunk in chunks] == [2, 3]
    assert [chunk.heading_path for chunk in chunks] == [
        "一级标题 > 小节甲",
        "一级标题 > 小节乙",
    ]
    assert [chunk.content for chunk in chunks] == [
        "## 小节甲\n\n甲的内容。",
        "## 小节乙\n\n乙的内容。\n\n更多内容。",
    ]
    assert [chunk.chunk_id for chunk in chunks] == ["notes.md::0", "notes.md::1"]
    assert chunks[0].source_type == "markdown"
    assert_chunks_valid(chunks, document)


def test_chunk_document_end_to_end_with_pdf(tmp_path):
    pdf_path = tmp_path / "sample.pdf"

    document = pymupdf.open()
    page1 = document.new_page()
    page1.insert_text((72, 72), "\n".join(["甲" * 40] * 25), fontname="china-s")
    page2 = document.new_page()
    page2.insert_text((72, 72), "Second page")
    document.save(pdf_path)
    document.close()

    parsed = extract_pdf_content(pdf_path)
    chunks = chunk_document(parsed)
    page1_text = parsed.pages[0].cleaned_text

    assert parsed.source_type == "pdf"
    assert len(page1_text) == 1024
    assert len(chunks) == 3
    assert [chunk.page_start for chunk in chunks] == [1, 1, 2]
    assert all(chunk.heading_path == "" for chunk in chunks)
    assert chunks[0].chunk_size == 600
    assert chunks[0].content == page1_text[:600]
    assert chunks[1].content == page1_text[500:]
    assert chunks[2].content == parsed.pages[1].cleaned_text
    assert_chunks_valid(chunks, parsed)
