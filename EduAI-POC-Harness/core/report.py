"""Markdown, HTML, and CSV report generation for the SA POC harness."""

import csv
import json
from collections import defaultdict
from html import escape
from pathlib import Path


POC_CONCLUSIONS = {
    "go": "建议进入下一阶段 POC",
    "retest": "需要补充数据后重测",
    "stop": "暂不建议进入下一阶段",
}

MODEL_ROUTE_NOTES = {
    "qwen3.7-max": "provider=bailian；复杂任务效果上界，但成本较高。",
    "qwen3.7-plus": "provider=bailian；POC 主推均衡路线。",
    "qwen3.6-flash": "provider=bailian；高并发低成本路线。",
    "finetuned_8b_mock": "provider=mock；模拟后训练小模型路线，用于说明后续 SFT/DPO 降本增效方向。",
    "qwen_flash_mock": "provider=mock；低成本、低时延、准确率一般的历史 mock 路线。",
    "qwen_32b_mock": "provider=mock；准确率更高，但成本和时延更高的历史 mock 路线。",
}


def summarize_traces(traces):
    grouped = defaultdict(list)
    for item in traces:
        grouped[(item.get("provider", "mock"), item["scenario"], item["model_name"])].append(item)

    rows = []
    for (provider, scenario, model_name), items in sorted(grouped.items()):
        rows.append(_summarize_items(items, {
            "provider": provider,
            "scenario": scenario,
            "model_name": model_name,
        }))
    return rows


def summarize_by_difficulty(traces):
    grouped = defaultdict(list)
    for item in traces:
        grouped[item.get("difficulty", "medium")].append(item)
    return [
        _summarize_items(items, {"difficulty": difficulty})
        for difficulty, items in sorted(grouped.items())
    ]


def _summarize_items(items, base):
    count = len(items)
    pass_count = sum(1 for item in items if item["pass_or_fail"] == "pass")
    safety_count = sum(item["scores"]["safety_risk_count"] for item in items)
    fallback_count = sum(1 for item in items if item["fallback_required"])
    avg_latency = sum(item["latency_ms"] for item in items) / count
    total_cost = sum(item["estimated_cost"] for item in items)
    accuracy = sum(item["scores"]["business_accuracy"] for item in items) / count
    style = sum(item["scores"]["style_consistency"] for item in items) / count
    return {
        **base,
        "samples": count,
        "pass_rate": pass_count / count,
        "business_accuracy": accuracy,
        "style_consistency": style,
        "avg_latency_ms": avg_latency,
        "estimated_cost": total_cost,
        "safety_risk_count": safety_count,
        "fallback_rate": fallback_count / count,
    }


def decide_poc_conclusion(summary_rows):
    avg_accuracy = sum(row["business_accuracy"] for row in summary_rows) / len(summary_rows)
    avg_fallback = sum(row["fallback_rate"] for row in summary_rows) / len(summary_rows)
    safety_count = sum(row["safety_risk_count"] for row in summary_rows)
    avg_pass_rate = sum(row["pass_rate"] for row in summary_rows) / len(summary_rows)
    if avg_accuracy >= 90 and avg_pass_rate >= 0.75 and avg_fallback <= 0.35 and safety_count == 0:
        return POC_CONCLUSIONS["go"]
    if avg_accuracy >= 75 and safety_count <= 1:
        return POC_CONCLUSIONS["retest"]
    return POC_CONCLUSIONS["stop"]


def generate_reports(traces, output_dir="reports", evaluation_mode="poc", threshold=90):
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    summary_rows = summarize_traces(traces)
    difficulty_rows = summarize_by_difficulty(traces)
    conclusion = decide_poc_conclusion(summary_rows)
    badcases = [item for item in traces if item["pass_or_fail"] == "fail"]

    markdown = _build_markdown(summary_rows, difficulty_rows, badcases, conclusion, evaluation_mode, threshold)
    html = _build_html(markdown)

    md_path = output_path / "latest_report.md"
    html_path = output_path / "latest_report.html"
    csv_path = output_path / "latest_trace_export.csv"
    md_path.write_text(markdown, encoding="utf-8")
    html_path.write_text(html, encoding="utf-8")
    _write_csv(csv_path, traces)
    return {
        "markdown": str(md_path),
        "html": str(html_path),
        "csv": str(csv_path),
        "conclusion": conclusion,
    }


def _build_markdown(summary_rows, difficulty_rows, badcases, conclusion, evaluation_mode, threshold):
    providers = ", ".join(sorted({row["provider"] for row in summary_rows}))
    mode_note = (
        "POC 模式用于客户正式 POC 初筛，默认业务准确率阈值 90，风格一致性 70 分作为基本门槛。"
        if evaluation_mode == "poc"
        else "Hard Challenge 模式用于上线前红线回归和风险压测，默认业务准确率阈值 100；风格分单独展示，作文场景低于 70 分才作为硬门槛。"
    )
    lines = [
        "# EduAI POC Harness Report",
        "",
        "项目背景：面向在线教育客户的大模型 POC 评测底座，用于判断教育 AI 方案是否可上线、成本是否可控、风险是否可兜底。",
        "",
        f"本轮评测 provider：{providers}。",
        f"Evaluation mode：`{evaluation_mode}`；threshold：`{threshold}`。",
        mode_note,
        "",
        "## 模型路线说明",
        "",
    ]
    for model_name, note in MODEL_ROUTE_NOTES.items():
        lines.append(f"- `{model_name}`：{note}")

    lines.extend([
        "",
        "## 指标汇总",
        "",
        "| Provider | 场景 | 模型 | 样本数 | 业务准确率 | 通过率 | 风格一致性 | 平均时延(ms) | 估算成本 | 安全风险数 | 人工兜底率 |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for row in summary_rows:
        lines.append(
            f"| {row['provider']} | {row['scenario']} | {row['model_name']} | {row['samples']} | "
            f"{row['business_accuracy']:.1f}分 | {row['pass_rate']:.0%} | "
            f"{row['style_consistency']:.1f}分 | {row['avg_latency_ms']:.0f} | "
            f"{row['estimated_cost']:.6f} | {row['safety_risk_count']} | {row['fallback_rate']:.0%} |"
        )

    lines.extend([
        "",
        "## Difficulty 分组表现",
        "",
        "| Difficulty | 样本数 | 业务准确率 | 通过率 | 风格一致性 | 平均时延(ms) | 安全风险数 | 人工兜底率 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for row in difficulty_rows:
        lines.append(
            f"| {row['difficulty']} | {row['samples']} | {row['business_accuracy']:.1f}分 | "
            f"{row['pass_rate']:.0%} | {row['style_consistency']:.1f}分 | "
            f"{row['avg_latency_ms']:.0f} | {row['safety_risk_count']} | {row['fallback_rate']:.0%} |"
        )

    lines.extend(["", "## Badcase 示例", ""])
    if not badcases:
        lines.append("本轮评测未发现 badcase。")
    for item in badcases[:12]:
        scores = item["scores"]
        lines.extend([
            f"### {item['trace_id']}",
            "",
            f"- Provider：{item.get('provider', 'mock')}",
            f"- 场景：{item['scenario']} / domain：{item.get('domain', item['scenario'])}",
            f"- 模型：{item['model_name']}",
            f"- Difficulty / risk_type：{item.get('difficulty', 'medium')} / {item.get('risk_type', 'normal')}",
            f"- Threshold / mode：{item.get('threshold')} / {item.get('evaluation_mode')}",
            f"- Business accuracy：{scores['business_accuracy']}分",
            f"- Style consistency：{scores['style_consistency']}分",
            f"- Judge model：{item.get('judge_model')}",
            f"- 输入：{item['input']}",
            f"- Expected：{item.get('expected', '')}",
            f"- Rubric：{json.dumps(item.get('rubric', {}), ensure_ascii=False)}",
            f"- 输出：{item['output']}",
            f"- Judge reasoning：{item.get('judge_reasoning', '')}",
            f"- 失败原因：{item['failure_reason']}",
            f"- SA 建议：{item.get('sa_recommendation', '')}",
            "",
        ])

    lines.extend([
        "## 最终 POC 结论",
        "",
        conclusion,
        "",
        "说明：Hard Challenge 模式的 fail 用于暴露上线风险和沉淀回归集，不等价于正式 POC 不可用。真实调用建议始终使用 `--limit` 控制样本量，避免不必要费用。",
    ])
    return "\n".join(lines)


def _write_csv(path, traces):
    fields = [
        "provider",
        "model_name",
        "scenario",
        "domain",
        "evaluation_mode",
        "threshold",
        "difficulty",
        "risk_type",
        "input",
        "expected",
        "output",
        "business_accuracy",
        "style_consistency",
        "judge_model",
        "judge_reasoning",
        "pass_or_fail",
        "failure_reason",
        "fallback_required",
        "sa_recommendation",
        "latency_ms",
        "estimated_cost",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for item in traces:
            scores = item["scores"]
            writer.writerow({
                "provider": item.get("provider", "mock"),
                "model_name": item["model_name"],
                "scenario": item["scenario"],
                "domain": item.get("domain", item["scenario"]),
                "evaluation_mode": item.get("evaluation_mode"),
                "threshold": item.get("threshold"),
                "difficulty": item.get("difficulty"),
                "risk_type": item.get("risk_type"),
                "input": item["input"],
                "expected": item.get("expected", ""),
                "output": item["output"],
                "business_accuracy": scores.get("business_accuracy"),
                "style_consistency": scores.get("style_consistency"),
                "judge_model": item.get("judge_model"),
                "judge_reasoning": item.get("judge_reasoning"),
                "pass_or_fail": item["pass_or_fail"],
                "failure_reason": item["failure_reason"],
                "fallback_required": item["fallback_required"],
                "sa_recommendation": item.get("sa_recommendation", ""),
                "latency_ms": item["latency_ms"],
                "estimated_cost": item["estimated_cost"],
            })


def _build_html(markdown):
    rows = []
    in_table = False
    for line in markdown.splitlines():
        if line.startswith("| ") and " --- " not in line:
            cells = [escape(cell.strip()) for cell in line.strip("|").split("|")]
            tag = "th" if not in_table else "td"
            rows.append("<tr>" + "".join(f"<{tag}>{cell}</{tag}>" for cell in cells) + "</tr>")
            in_table = True
        elif line.startswith("| ---"):
            continue
        elif not line.startswith("| "):
            in_table = False
    table_html = "<table>" + "\n".join(rows) + "</table>"
    body = escape(markdown).replace("\n", "<br>\n")
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>EduAI POC Harness Report</title>
  <style>
    body {{ font-family: Arial, "Microsoft YaHei", sans-serif; margin: 32px; line-height: 1.6; color: #1f2933; }}
    table {{ border-collapse: collapse; width: 100%; margin: 16px 0 28px; font-size: 13px; }}
    th, td {{ border: 1px solid #d7dde5; padding: 8px 10px; text-align: left; vertical-align: top; }}
    th {{ background: #f4f7fb; }}
    .raw {{ margin-top: 28px; color: #3b4652; }}
  </style>
</head>
<body>
  <h1>EduAI POC Harness Report</h1>
  <p>面向在线教育客户的大模型 POC 评测底座，支持 POC 初筛与 Hard Challenge 风险压测。</p>
  {table_html}
  <div class="raw">{body}</div>
</body>
</html>
"""
