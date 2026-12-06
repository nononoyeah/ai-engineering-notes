"""运行分块策略对比评测，输出 JSON 与 Markdown 对比报告。

在项目根目录执行：
- Markdown 模式（自写样例）：python tests/chunk_evaluation/run_evaluation.py
- PDF 模式（真实文档）：python tests/chunk_evaluation/run_evaluation.py --pdf <路径>
"""

import argparse
import json
import sys
from pathlib import Path

# 以脚本位置定位项目根目录，保证依赖可导入且输出路径不受工作目录影响
PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.document_parser.markdown_parser import extract_markdown_content
from backend.app.document_parser.pdf_parser import extract_pdf_content

from metrics import compute_metrics, validated_traceability
from strategies import (
    baseline_chunks,
    build_full_text,
    fixed_size_chunks,
    structure_aware_chunks,
)

SAMPLE_PATH = Path(__file__).parent / "fixtures" / "evaluation_sample.md"
SAMPLE_RELATIVE = "tests/chunk_evaluation/fixtures/evaluation_sample.md"
OUTPUT_DIR = PROJECT_ROOT / "output"

CHUNK_SIZE = 600
CHUNK_OVERLAP = 100
BASELINE_PREVIEW_CHARS = 300
PDF_SAMPLE_BLOCKS = 12

# 展示名与 JSON 键的映射，两种格式共用同一份指标数据
STRATEGY_ORDER = [
    ("baseline", "整文档 Baseline"),
    ("fixed_size", "固定长度"),
    ("structure_aware", "结构感知"),
]

MARKDOWN_LIMITATIONS = [
    "长度按字符计数，中英文同一阈值；接入 Embedding 后应改为按 Token 计数。",
    "分块对代码块与表格无感知，超长代码块可能被长度硬切，表格可能被截断。",
    "本轮样例为 Markdown；PDF 软换行不重组，结论向 PDF 外推需谨慎。",
]

PDF_LIMITATIONS = [
    "长度按字符计数，中英文同一阈值；接入 Embedding 后应改为按 Token 计数。",
    "页眉页脚未剔除，可能混入块正文；分块对代码块与表格无感知。",
    "PDF 解析不产出标题路径，标题路径保留率对三种策略均为 0%。",
    "PDF 软换行不重组，段落按空行识别；跨页段落会被切断（结构感知不跨页合并）。",
]


def parse_args():
    parser = argparse.ArgumentParser(description="分块策略对比评测")
    parser.add_argument(
        "--pdf",
        metavar="PATH",
        default=None,
        help="PDF 模式：真实 PDF 文档路径；缺省运行 Markdown 模式",
    )
    return parser.parse_args()


def resolve_mode(args):
    """按命令行参数选择模式，返回模式、文档、样例标签、报告后缀和限制清单。"""
    if args.pdf:
        pdf_path = Path(args.pdf)
        return (
            "pdf",
            extract_pdf_content(pdf_path),
            str(pdf_path),
            "_pdf",
            PDF_LIMITATIONS,
        )

    return (
        "markdown",
        extract_markdown_content(SAMPLE_PATH),
        SAMPLE_RELATIVE,
        "",
        MARKDOWN_LIMITATIONS,
    )


def load_records(document):
    """运行三种策略，返回 JSON 键到记录列表的映射。"""
    return {
        "baseline": baseline_chunks(document),
        "fixed_size": fixed_size_chunks(document, CHUNK_SIZE, CHUNK_OVERLAP),
        "structure_aware": structure_aware_chunks(document),
    }


def build_metrics(document, records_by_strategy):
    """统计三种策略的六项指标。"""
    metrics = {}

    for key, _ in STRATEGY_ORDER:
        if key == "structure_aware":
            metrics[key] = compute_metrics(
                records_by_strategy[key],
                traceability=validated_traceability(document),
            )
        else:
            metrics[key] = compute_metrics(records_by_strategy[key])

    return metrics


def format_number(value):
    """数值按需要保留小数位展示，整数不带小数点。"""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def sample_indices(count, size):
    """确定性等距抽样索引，不足 size 时全量返回。"""
    if count <= size:
        return list(range(count))

    step = (count - 1) / (size - 1)
    return sorted({round(index * step) for index in range(size)})


def build_report_json(document, sample_label, metrics_by_strategy, limitations):
    """构造写入 JSON 文件的报告数据。"""
    full, _ = build_full_text(document)

    return {
        "sample": {
            "path": sample_label,
            "sections": document.total_pages,
            "total_chars": len(full),
        },
        "params": {
            "chunk_size": CHUNK_SIZE,
            "chunk_overlap": CHUNK_OVERLAP,
        },
        "strategies": {
            key: metrics_by_strategy[key] for key, _ in STRATEGY_ORDER
        },
        "limitations": limitations,
    }


def build_report_markdown(
    document,
    records_by_strategy,
    metrics_by_strategy,
    mode,
    sample_label,
    limitations,
):
    """构造写入 Markdown 文件的对比报告。"""
    full, _ = build_full_text(document)
    unit = "节" if mode == "markdown" else "页"
    lines = [
        "# 分块策略对比评测报告",
        "",
        f"样例：`{sample_label}`（{document.total_pages} {unit}，全文 {len(full)} 字符）",
        f"分块参数：chunk_size={CHUNK_SIZE}，chunk_overlap={CHUNK_OVERLAP}（两种策略一致）",
        "",
        "## 指标对比",
        "",
        "| 指标 | 整文档 Baseline | 固定长度 | 结构感知 |",
        "| --- | --- | --- | --- |",
    ]

    manual_rows = [
        "段落/句子完整性（人工评估）",
        "代码块/表格完整性（人工评估）",
    ]
    metric_keys = [
        "块数量",
        "平均块长度",
        "最大块长度",
        "重叠字符总量",
        "标题路径保留率",
        "来源追溯完整性",
    ]

    for metric_key in metric_keys:
        cells = []
        for key, _ in STRATEGY_ORDER:
            value = metrics_by_strategy[key][metric_key]
            if metric_key == "标题路径保留率":
                cells.append(f"{format_number(value * 100)}%")
            else:
                cells.append(format_number(value))
        lines.append(f"| {metric_key} | " + " | ".join(cells) + " |")

    for row in manual_rows:
        lines.append(f"| {row} | 人工评估 | 人工评估 | 人工评估 |")

    if mode == "pdf":
        lines.extend(
            [
                "",
                "说明：PDF 解析结果不含标题路径，标题路径保留率对三种策略均为 0%，"
                "不代表结构感知失效。",
            ]
        )

    lines.extend(["", "## 块内容明细", ""])

    if mode == "pdf":
        lines.append(
            f"全书块数过多，以下为每策略确定性等距抽样 {PDF_SAMPLE_BLOCKS} 块。"
        )
        lines.append("")

    for key, display in STRATEGY_ORDER:
        records = records_by_strategy[key]
        lines.extend([f"### {display}", ""])

        if key == "baseline":
            preview = records[0].content[:BASELINE_PREVIEW_CHARS]
            lines.append(
                f"单块 {len(records[0].content)} 字符，此处仅展示前 "
                f"{BASELINE_PREVIEW_CHARS} 字符。"
            )
            lines.extend(["", "````", preview, "````", ""])
            continue

        indices = (
            list(range(len(records)))
            if mode == "markdown"
            else sample_indices(len(records), PDF_SAMPLE_BLOCKS)
        )

        for index in indices:
            record = records[index]
            if key == "structure_aware":
                heading = record.heading_path or "（无标题）"
                detail = (
                    f"块 {index}（{len(record.content)} 字符，{record.source}，"
                    f"标题路径：{heading}，全文 [{record.start}, {record.end}]）"
                )
            else:
                detail = (
                    f"块 {index}（{len(record.content)} 字符，整篇，"
                    f"全文 [{record.start}, {record.end}]）"
                )
            lines.extend([detail, "", "````", record.content, "````", ""])

    lines.extend(["## 已知限制", ""])
    lines.extend(
        f"{position}. {text}" for position, text in enumerate(limitations, 1)
    )

    if mode == "markdown":
        manual_note = [
            "段落/句子完整性与代码块/表格完整性由人工对照上方块内容明细评估：",
            "重点检查超长段所在块的句子边界、代码块是否被硬切（关注字典常量）、"
            "表格是否被截断。",
        ]
    else:
        manual_note = [
            "段落/句子完整性与代码块/表格完整性由人工对照上方抽样块评估：",
            "重点检查跨页段落是否被切断、句子边界是否落在句中、"
            "页眉页脚是否混入块正文。",
        ]

    lines.extend(["", "## 人工评估项说明", ""])
    lines.extend(manual_note)
    lines.append("")

    return "\n".join(lines)


def main():
    args = parse_args()
    mode, document, sample_label, suffix, limitations = resolve_mode(args)
    records_by_strategy = load_records(document)
    metrics_by_strategy = build_metrics(document, records_by_strategy)
    report_json = build_report_json(
        document, sample_label, metrics_by_strategy, limitations
    )
    report_markdown = build_report_markdown(
        document,
        records_by_strategy,
        metrics_by_strategy,
        mode,
        sample_label,
        limitations,
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = OUTPUT_DIR / f"chunk_evaluation{suffix}.json"
    md_path = OUTPUT_DIR / f"chunk_evaluation{suffix}.md"
    json_path.write_text(
        json.dumps(report_json, ensure_ascii=False, indent=4) + "\n",
        encoding="utf-8",
    )
    md_path.write_text(report_markdown, encoding="utf-8")

    print(f"JSON 报告：{json_path}")
    print(f"Markdown 报告：{md_path}")


if __name__ == "__main__":
    main()
