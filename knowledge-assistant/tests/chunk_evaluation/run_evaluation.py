"""运行分块策略对比评测，输出 JSON 与 Markdown 对比报告。

在项目根目录执行：python tests/chunk_evaluation/run_evaluation.py
报告写入 output/chunk_evaluation.json 与 output/chunk_evaluation.md。
"""

import json
import sys
from pathlib import Path

# 以脚本位置定位项目根目录，保证依赖可导入且输出路径不受工作目录影响
PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.document_parser.markdown_parser import extract_markdown_content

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
JSON_PATH = OUTPUT_DIR / "chunk_evaluation.json"
MD_PATH = OUTPUT_DIR / "chunk_evaluation.md"

CHUNK_SIZE = 600
CHUNK_OVERLAP = 100

# 展示名与 JSON 键的映射，两种格式共用同一份指标数据
STRATEGY_ORDER = [
    ("baseline", "整文档 Baseline"),
    ("fixed_size", "固定长度"),
    ("structure_aware", "结构感知"),
]

LIMITATIONS = [
    "长度按字符计数，中英文同一阈值；接入 Embedding 后应改为按 Token 计数。",
    "分块对代码块与表格无感知，超长代码块可能被长度硬切，表格可能被截断。",
    "本轮样例为 Markdown；PDF 软换行不重组，结论向 PDF 外推需谨慎。",
]

BASELINE_PREVIEW_CHARS = 300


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


def build_report_json(document, metrics_by_strategy):
    """构造写入 JSON 文件的报告数据。"""
    full, _ = build_full_text(document)

    return {
        "sample": {
            "path": SAMPLE_RELATIVE,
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
        "limitations": LIMITATIONS,
    }


def build_report_markdown(document, records_by_strategy, metrics_by_strategy):
    """构造写入 Markdown 文件的对比报告。"""
    full, _ = build_full_text(document)
    lines = [
        "# 分块策略对比评测报告",
        "",
        f"样例：`{SAMPLE_RELATIVE}`（{document.total_pages} 节，全文 {len(full)} 字符）",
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

    lines.extend(["", "## 块内容明细", ""])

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

        for index, record in enumerate(records):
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
    lines.extend(f"{position}. {text}" for position, text in enumerate(LIMITATIONS, 1))
    lines.extend(
        [
            "",
            "## 人工评估项说明",
            "",
            "段落/句子完整性与代码块/表格完整性由人工对照上方块内容明细评估：",
            "重点检查超长段所在块的句子边界、代码块是否被硬切（关注字典常量）、"
            "表格是否被截断。",
            "",
        ]
    )

    return "\n".join(lines)


def main():
    document = extract_markdown_content(SAMPLE_PATH)
    records_by_strategy = load_records(document)
    metrics_by_strategy = build_metrics(document, records_by_strategy)
    report_json = build_report_json(document, metrics_by_strategy)
    report_markdown = build_report_markdown(
        document, records_by_strategy, metrics_by_strategy
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    JSON_PATH.write_text(
        json.dumps(report_json, ensure_ascii=False, indent=4) + "\n",
        encoding="utf-8",
    )
    MD_PATH.write_text(report_markdown, encoding="utf-8")

    print(f"JSON 报告：{JSON_PATH}")
    print(f"Markdown 报告：{MD_PATH}")


if __name__ == "__main__":
    main()
