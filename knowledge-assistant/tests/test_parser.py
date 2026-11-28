from backend.app.document_parser.pipeline import process_document

document, output_files = process_document(
    # file_path="E:\\ai\\ai_explore\\书籍\\AI工程：大模型应用开发实战.pdf",  # 或 "你的笔记.md"
    file_path="E:\\ai\\ai_explore\\obsidian\\个人知识库 AI 助手\\openspec简介.md",
    output_dir="output",
)

print(f"文件名：{document.filename}")
print(f"来源类型：{document.source_type}")
print(f"总段数：{document.total_pages}")  # PDF 为页数，Markdown 为节数
print(f"JSON：{output_files['json']}")
print(f"TXT：{output_files['txt']}")