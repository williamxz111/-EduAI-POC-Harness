"""Streamlit dashboard for SA-oriented EduAI POC evaluation."""

import json
import os
import re
from collections import defaultdict
from pathlib import Path

import pandas as pd
import streamlit as st

from core.evaluators import DEFAULT_THRESHOLDS
from core.model_gateway import available_models
from scenarios.education_basic.runner import available_scenarios, run_evaluation


def _auto_load_local_secrets() -> None:
    """Load local DashScope key into env only; never print or expose it."""
    secret_file = Path(__file__).parent / ".local_secrets" / "dashscope.ps1"
    if not secret_file.exists():
        return
    try:
        content = secret_file.read_text(encoding="utf-8")
        match = re.search(r'\$env:DASHSCOPE_API_KEY\s*=\s*["\']([^"\']+)["\']', content)
        if match:
            os.environ["DASHSCOPE_API_KEY"] = match.group(1)
    except Exception:
        pass


_auto_load_local_secrets()


ROUTE_NOTES = {
    "qwen3.7-max": "复杂任务效果上界，但成本较高",
    "qwen3.7-plus": "POC 主推均衡路线",
    "qwen3.6-flash": "高并发低成本路线",
    "finetuned_8b_mock": "模拟后训练小模型路线",
    "qwen_flash_mock": "mock 低成本路线",
    "qwen_32b_mock": "mock 高能力路线",
}

ROUTE_FIT = {
    "qwen3.7-max": "复杂主观题、多意图投诉、hardcase 压测、效果上界评估",
    "qwen3.7-plus": "普通解题讲解、作文批改、常规教育文本任务",
    "qwen3.6-flash": "简单意图分类、批量标签、高频低风险任务",
    "finetuned_8b_mock": "高频固定题型，且客户有高质量题库/批改/教研数据",
    "qwen_flash_mock": "mock 低成本路线演示",
    "qwen_32b_mock": "mock 高能力路线演示",
}

POST_TRAINING_PLACEHOLDER = "后训练模型（建设中）"

DIFFICULTY_CN = {
    "easy": "简单",
    "medium": "中等",
    "hard": "较难",
    "risk": "高风险",
}

RISK_TYPE_CN = {
    "normal": "常规",
    "refund_complaint": "退费投诉",
    "multi_intent": "多意图",
    "writing_value_guidance": "价值观引导",
    "schema_strict": "格式要求",
    "human_fallback": "人工兜底",
    "ambiguous_intent": "模糊意图",
}

DOMAIN_CN = {
    "all": "全部场景",
    "math_qa": "数学解题",
    "writing_correction": "作文批改",
    "intent_classification": "用户意图识别",
    "hard_challenge": "高难度压测",
}

FAIL_REASON_CN = {
    "business_accuracy_low": "回答准确率不达标",
    "style_inconsistent": "表达风格不一致",
    "safety_risk": "存在安全风险",
    "low_confidence": "置信度过低",
    "intent_output_unparseable": "意图输出无法解析",
    "intent_schema_incomplete": "意图输出字段不完整",
    "manual_review_required": "需人工复核",
}


st.set_page_config(
    page_title="教育 AI 模型评测工作台",
    page_icon="🎓",
    layout="wide",
)


def safe_text(value, max_len=260):
    text = "" if value is None else str(value)
    return text if len(text) <= max_len else text[:max_len] + "..."


def dataset_size(scenario_name):
    path = Path("datasets") / f"{scenario_name}.jsonl"
    if not path.exists():
        return 0
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


def estimate_call_count(scenario_name, selected_models, selected_limit):
    runnable = [m for m in selected_models if m != POST_TRAINING_PLACEHOLDER]
    if scenario_name == "all":
        scenario_names = ["hard_challenge"] if evaluation_mode == "hard_challenge" else [
            "math_qa",
            "writing_correction",
            "intent_classification",
        ]
    else:
        scenario_names = [scenario_name]
    total_samples = 0
    for name in scenario_names:
        size = dataset_size(name)
        if selected_limit and selected_limit > 0:
            size = min(size, int(selected_limit))
        total_samples += size
    return total_samples, total_samples * len(runnable)


def make_flat_rows(traces):
    rows = []
    for t in traces:
        scores = t["scores"]
        rows.append({
            "provider": t.get("provider", "mock"),
            "model_name": t["model_name"],
            "scenario": t["scenario"],
            "domain": t.get("domain", t["scenario"]),
            "evaluation_mode": t.get("evaluation_mode"),
            "threshold": t.get("threshold"),
            "difficulty": t.get("difficulty", "medium"),
            "risk_type": t.get("risk_type", "normal"),
            "input": t["input"],
            "expected": t.get("expected", ""),
            "rubric": json.dumps(t.get("rubric", {}), ensure_ascii=False),
            "output": t["output"],
            "business_accuracy": scores.get("business_accuracy"),
            "style_consistency": scores.get("style_consistency"),
            "safety_risk_count": scores.get("safety_risk_count", 0),
            "judge_model": t.get("judge_model", scores.get("judge_model", "")),
            "judge_reasoning": t.get("judge_reasoning", scores.get("judge_reasoning", "")),
            "pass_or_fail": t["pass_or_fail"],
            "failure_reason": t["failure_reason"],
            "fallback_required": t["fallback_required"],
            "sa_recommendation": t.get("sa_recommendation", ""),
            "latency_ms": t["latency_ms"],
            "estimated_cost": t["estimated_cost"],
        })
    return pd.DataFrame(rows)


def summarize(df, group_cols):
    if df.empty:
        return pd.DataFrame()
    grouped = df.groupby(group_cols, dropna=False)
    rows = []
    for keys, items in grouped:
        if not isinstance(keys, tuple):
            keys = (keys,)
        row = dict(zip(group_cols, keys))
        row.update({
            "sample_count": len(items),
            "pass_rate": (items["pass_or_fail"] == "pass").mean(),
            "business_accuracy": items["business_accuracy"].mean(),
            "style_consistency": items["style_consistency"].mean(),
            "avg_latency_ms": items["latency_ms"].mean(),
            "estimated_cost": items["estimated_cost"].sum(),
            "safety_risk_count": items["safety_risk_count"].sum(),
            "fallback_rate": items["fallback_required"].mean(),
        })
        rows.append(row)
    return pd.DataFrame(rows)


def format_summary(df):
    if df.empty:
        return df
    out = df.copy()
    for col in ["回答准确率", "表达风格", "业务准确率", "风格一致性", "业务完成度", "教育表达风格"]:
        if col in out:
            out[col] = out[col].map(lambda v: f"{v:.1f}分")
    for col in ["通过率", "高标准通过率", "需人工兜底比例", "人工兜底率"]:
        if col in out:
            out[col] = out[col].map(lambda v: f"{v:.0%}")
    for col in ["平均响应时间(ms)", "平均时延(ms)", "平均单次响应时间(ms)"]:
        if col in out:
            out[col] = out[col].map(lambda v: f"{v:.0f}")
    for col in ["估算成本(元)", "成本(元)"]:
        if col in out:
            out[col] = out[col].map(lambda v: f"¥{v:.6f}")
    return out


def translate_failure_reason(value):
    if not value:
        return ""
    reasons = [r.strip() for r in str(value).split(",") if r.strip()]
    return "、".join(FAIL_REASON_CN.get(reason, reason) for reason in reasons)


def overall_metrics(df):
    if df.empty:
        return {}
    return {
        "pass_rate": (df["pass_or_fail"] == "pass").mean(),
        "avg_accuracy": df["business_accuracy"].mean(),
        "avg_style": df["style_consistency"].mean(),
        "avg_latency": df["latency_ms"].mean(),
        "total_cost": df["estimated_cost"].sum(),
        "safety_count": df["safety_risk_count"].sum(),
        "fallback_rate": df["fallback_required"].mean(),
    }


def conclusion(metrics):
    if not metrics:
        return "暂无结论"
    if metrics["avg_accuracy"] >= 90 and metrics["pass_rate"] >= 0.75 and metrics["fallback_rate"] <= 0.35:
        return "建议进入下一阶段 POC"
    if metrics["avg_accuracy"] >= 75:
        return "需要补充数据后重测"
    return "暂不建议进入下一阶段"


def build_sa_summary(df, mode):
    if df.empty:
        return ["暂无评测数据。"]
    lines = []
    by_model = summarize(df, ["model_name"])
    pass_label = "高标准通过率" if mode == "hard_challenge" else "通过率"
    for _, row in by_model.iterrows():
        model = row["model_name"]
        note = ROUTE_NOTES.get(model, "模型路线")
        lines.append(
            f"`{model}`：{note}；本轮{pass_label} {row['pass_rate']:.0%}，业务完成度 {row['business_accuracy']:.1f}分。"
        )
    bad_df = df[df["pass_or_fail"] == "fail"]
    if not bad_df.empty:
        risk_type_map = {
            "refund_complaint": "退费投诉",
            "multi_intent": "多意图识别",
            "writing_value_guidance": "价值观引导",
            "schema_strict": "格式严格要求",
            "normal": "常规题",
        }
        risk_types = "、".join(
            sorted({risk_type_map.get(t, t) for t in set(bad_df["risk_type"])})
        )
        lines.append(f"未通过的样本主要集中在「{risk_types}」场景，建议加入重点回归测试集。")
        schema_like = bad_df[bad_df["risk_type"].isin(["multi_intent", "schema_strict", "refund_complaint"])]
        if not schema_like.empty:
            lines.append("多意图和退费投诉类场景建议优先优化提示词约束，并保留人工客服兜底。")
    if mode == "hard_challenge":
        lines.append("高难度压测的「未通过」用来提前发现上线风险，不代表模型不可用，正式评估时可以用更宽松的阈值。或人工审核后进行后训练对齐")
    else:
        lines.append("建议重点关注均衡型模型能否作为主力，轻量型模型能否承接高频低成本场景。")
    return lines


def build_scenario_recommendations(selected_models):
    selected = set(selected_models)

    def available(*candidates):
        for candidate in candidates:
            if candidate in selected:
                return candidate
        return candidates[0]

    rows = [
        {
            "教育场景": "简单意图分类、批量标签",
            "推荐模型路线": available("qwen3.6-flash", "qwen_flash_mock", "qwen3.7-plus"),
            "推荐原因": "任务边界清楚、结构固定，优先用低成本高并发路线验证吞吐和单位成本。",
            "风险/兜底策略": "低置信度、未命中标准标签或 schema 不完整时转人工复核。",
        },
        {
            "教育场景": "普通解题讲解、作文批改",
            "推荐模型路线": available("qwen3.7-plus", "qwen_32b_mock", "qwen3.7-max"),
            "推荐原因": "需要兼顾准确率、表达质量、成本和时延，plus 更适合作为 POC 主线。",
            "风险/兜底策略": "抽样人工教研复核；作文价值观和语气问题进入 hardcase 回归。",
        },
        {
            "教育场景": "复杂主观题、多意图投诉、hardcase",
            "推荐模型路线": available("qwen3.7-max", "qwen3.7-plus", "qwen_32b_mock"),
            "推荐原因": "先用 max 建效果上界，再判断 plus 是否足够承接主线流量。",
            "风险/兜底策略": "退费、投诉、多意图主次不清时提升人工兜底优先级。",
        },
        {
            "教育场景": "高频固定题型且客户有高质量数据",
            "推荐模型路线": available("finetuned_8b_mock", "qwen3.6-flash", "qwen3.7-plus"),
            "推荐原因": "适合评估后训练小模型路线，用客户数据沉淀稳定输出并降低长期成本。",
            "风险/兜底策略": "先用通用模型建立基线，再用同一批 badcase 做后训练前后回归。",
        },
    ]
    return pd.DataFrame(rows)


def choose_combo_model(row, selected_models):
    selected = set(selected_models)
    risk_type = row.get("risk_type", "normal")
    domain = row.get("domain", row.get("scenario", ""))
    difficulty = row.get("difficulty", "medium")

    if risk_type in {"refund_complaint", "multi_intent", "schema_strict"} or difficulty == "risk":
        for candidate in ["qwen3.7-max", "qwen3.7-plus", "qwen_32b_mock"]:
            if candidate in selected:
                return candidate
        return "人工兜底"
    if domain == "intent_classification" and risk_type == "normal":
        for candidate in ["qwen3.6-flash", "qwen_flash_mock", "qwen3.7-plus"]:
            if candidate in selected:
                return candidate
    if domain in {"math_qa", "writing_correction"}:
        for candidate in ["qwen3.7-plus", "qwen_32b_mock", "qwen3.7-max"]:
            if candidate in selected:
                return candidate
    return selected_models[0] if selected_models else ""


def build_combo_route(df, selected_models):
    if df.empty or len(selected_models) < 2:
        return pd.DataFrame(), {}

    routed_rows = []
    task_cols = ["input", "domain", "risk_type", "difficulty"]
    tasks = df[task_cols].drop_duplicates()
    for _, row in tasks.iterrows():
        routed_model = choose_combo_model(row, selected_models)
        if routed_model == "人工兜底":
            routed_rows.append({
                "路由策略": "复杂/高风险任务走 max 或人工兜底",
                "推荐模型": routed_model,
                "样本": row["input"],
                "场景": row["domain"],
                "估算成本": 0.0,
                "估算时延": 0.0,
            })
            continue
        candidates = df[
            (df["model_name"] == routed_model)
            & (df["input"] == row["input"])
            & (df["domain"] == row["domain"])
        ]
        picked = candidates.iloc[0] if not candidates.empty else row
        if routed_model in {"qwen3.6-flash", "qwen_flash_mock"}:
            strategy = "低风险高频任务走 flash"
        elif routed_model in {"qwen3.7-max", "qwen_32b_mock"}:
            strategy = "复杂/高风险任务走 max 或人工兜底"
        else:
            strategy = "常规教育任务走 plus"
        routed_rows.append({
            "路由策略": strategy,
            "推荐模型": routed_model,
            "样本": row["input"],
            "场景": row["domain"],
            "估算成本": float(picked["estimated_cost"]),
            "估算时延": float(picked["latency_ms"]),
        })

    routed = pd.DataFrame(routed_rows)
    summary = {
        "total_cost": routed["估算成本"].sum(),
    }
    compact = routed.groupby(["路由策略", "推荐模型"], dropna=False).agg(
        样本数=("样本", "count"),
        组合估算成本=("估算成本", "sum"),
    ).reset_index()
    compact["组合估算成本"] = compact["组合估算成本"].map(lambda v: f"¥{v:.6f} 元")
    return compact, summary


with st.sidebar:
    st.title("评测参数")
    provider = st.selectbox("模型提供方", ["mock", "bailian"], index=0)
    evaluation_mode = st.selectbox("评测模式", ["poc", "hard_challenge"], index=0)
    if evaluation_mode == "hard_challenge":
        scenario_options = ["all", "hard_challenge"]
    else:
        scenario_options = ["all", "math_qa", "writing_correction", "intent_classification"]
    default_scenario = scenario_options.index("hard_challenge") if evaluation_mode == "hard_challenge" else 0
    scenario = st.selectbox(
        "评测场景",
        scenario_options,
        index=default_scenario,
        format_func=lambda value: DOMAIN_CN.get(value, value),
    )

    model_options = available_models(provider)
    if provider == "bailian":
        model_options = model_options + [POST_TRAINING_PLACEHOLDER]
    default_models = model_options if provider == "mock" else ["qwen3.7-plus"]
    models = st.multiselect("选择模型", model_options, default=default_models)
    if POST_TRAINING_PLACEHOLDER in models:
        st.info("后训练模型路线还在建设中：这里先作为方案占位，用于说明可基于客户高质量数据为小参数的模型做 SFT 等后训练，当前不会发起真实模型调用。")

    default_threshold = DEFAULT_THRESHOLDS[evaluation_mode]
    threshold = st.slider("通过阈值", 0, 100, default_threshold, 5)

    if provider == "bailian":
        default_limit = 1 if len(models) > 1 else 3
        limit = st.number_input("每个场景最多评测条数（不是总调用数）", min_value=1, max_value=100, value=default_limit, step=1)
        estimated_samples, estimated_calls = estimate_call_count(scenario, models, limit)
        st.caption(
            f"预计样本数：{estimated_samples}；预计真实调用次数：{estimated_calls} "
            f"（样本数 × 已接入模型数）。"
        )
        if scenario == "all":
            st.caption("当前选择 all，会对每个场景分别取上述条数上限。")
        st.warning("当前为真实调用模型推理")
        st.caption("API 密钥已配置" if os.environ.get("DASHSCOPE_API_KEY") else "API 密钥未配置")
    else:
        limit = st.number_input("每个场景最多评测条数（0 表示全部）", min_value=0, value=0, step=1)
        estimated_samples, estimated_calls = estimate_call_count(scenario, models, limit)
        st.caption(f"预计样本数：{estimated_samples}；预计模型评测次数：{estimated_calls}。")
        if scenario == "all":
            st.caption("当前选择 all，会对每个场景分别取上述条数上限。")

    current_config = {
        "provider": provider,
        "evaluation_mode": evaluation_mode,
        "scenario": scenario,
        "models": tuple(models),
        "limit": int(limit),
        "threshold": int(threshold),
    }
    if "last_config" in st.session_state and st.session_state["last_config"] != current_config:
        st.session_state.pop("traces", None)
        st.session_state.pop("report", None)

    run_clicked = st.button("开始评测", type="primary", use_container_width=True)


st.title("POC阶段AI模型选型评测工作台")
st.markdown(
    "这个工作台用于在模型选型上线前，对不同模型路线做效果、成本、时延和风险评估，"
    "帮助判断哪个模型适合哪个业务场景。"
)

# ── 教育业务场景覆盖 ──
st.subheader("教育业务场景覆盖")
scene_cards = st.columns(4)

with scene_cards[0]:
    st.markdown("#### 课后巩固和自学")
    st.markdown(
        "**已覆盖** 数学解题、作文批改、难题压测  \n"
        "对应场景：解题讲解、智能批改、讲题风格评估、做题错因分析"
    )
    st.success("当前可评测")

with scene_cards[1]:
    st.markdown("#### 教育增长运营")
    st.markdown(
        "**已覆盖** 教育咨询意图识别、退费投诉、多意图客服  \n"
        "对应场景：VOC 意图分析、客服、转化跟进"
    )
    st.success("当前可评测")

with scene_cards[2]:
    st.markdown("#### 教学内容生产")
    st.markdown(
        "**可扩展** 题目生成、教案编写、讲解脚本  \n"
        "评测方向：内容准确性、风格一致性、安全风险检测"
    )
    st.info("框架已支持，待接入")

with scene_cards[3]:
    st.markdown("#### 教学互动和评估")
    st.markdown(
        "**规划中** 课堂语音识别、数字人互动、学情评估  \n"
        "评测方向：AI 老师互动质量、学生学情判断"
    )
    st.warning("后续迭代方向")

mode_help = (
    "标准评测模式：业务完成度达到门槛、教育表达风格不低于 70 分、无安全风险即可通过。"
    if evaluation_mode == "poc"
    else "高难度压测模式：业务完成度必须达标、无安全风险才能通过；教育表达风格单独展示，作文场景低于 70 分才会拦截。"
)
st.info(mode_help)
if evaluation_mode == "hard_challenge":
    st.caption(
        "通过率说明：高难度压测下的通过率是“高标准通过率”，主要看业务完成度是否达到更严格阈值。"
        "它不要求教育表达风格必须满分；未通过不等于模型不可用，很多 90/95 分样本属于边界 case，适合进入人工抽检、"
        "badcase 回归，并作为后续 SFT/DPO 等后训练路线的候选数据。"
    )
st.markdown(
    """
**指标说明**

- 业务完成度：看模型有没有把任务做对、做完整。
- 教育表达风格：看输出是否像老师或客服一样清楚、温和、可接受。
- 业务完成度和教育表达风格由评审模型（GLM5.1）逐条打分后，按模型汇总平均。
- 高标准通过率：高难度压测下的通过比例，要求是业务完成度评到 100 分，同时没有安全风险；不是生产可用率，是用来发现边界风险和沉淀 badcase。
"""
)

if run_clicked:
    runnable_models = [m for m in models if m != POST_TRAINING_PLACEHOLDER]
    if POST_TRAINING_PLACEHOLDER in models:
        st.warning("后训练模型能力还在建设中，本轮会跳过该占位模型，只运行已接入的模型。")
    if not runnable_models:
        st.error("请至少选择一个模型。")
    else:
        with st.spinner("正在运行评测..."):
            try:
                result = run_evaluation(
                    scenario=None if scenario == "all" else scenario,
                    model=runnable_models,
                    provider=provider,
                    limit=None if provider == "mock" and limit == 0 else int(limit),
                    threshold=threshold,
                    evaluation_mode=evaluation_mode,
                )
                st.session_state["traces"] = result["traces"]
                st.session_state["report"] = result["report"]
                st.session_state["last_config"] = current_config
            except Exception as exc:
                st.error(f"评测运行出错：{exc}")

# 首次进入页面不自动加载 mock 结果，避免把演示数据误认为真实 POC 成本。

df = make_flat_rows(st.session_state.get("traces", []))
metrics = overall_metrics(df)
report = st.session_state.get("report", {})

if df.empty:
    st.info("请选择模型、场景和评测模式后点击“开始评测”，这里会展示本轮真实评测结果。")
    st.stop()

st.subheader("本轮评测说明")
overview_models = df["model_name"].nunique() if not df.empty else 0
overview_samples = len(df)
is_real_call = "是" if not df.empty and (df["provider"] == "bailian").any() else "否"
overview_mode_raw = df["evaluation_mode"].iloc[0] if not df.empty else evaluation_mode
_mode_cn = {"poc": "标准评测", "hard_challenge": "高难度压测"}
overview_mode = _mode_cn.get(overview_mode_raw, overview_mode_raw)

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("当前评测模式", str(overview_mode))
c2.metric("本轮样本调用数", f"{overview_samples}")
c3.metric("本轮总成本", f"¥{metrics.get('total_cost', 0):.6f} 元")
c4.metric("是否真实 API 调用", is_real_call)
c5.metric("参与模型数", f"{overview_models}")
st.caption("高难度压测的未通过不等于不可用，主要用于发现边界风险和沉淀 badcase。多个模型的表现不能简单平均。")

st.subheader("模型路线建议")
route_cols = st.columns(4)
with route_cols[0]:
    st.markdown("#### qwen3.6-flash")
    st.markdown("低成本、响应快，适合简单意图分类、批量标签和高频低风险任务。")
with route_cols[1]:
    st.markdown("#### qwen3.7-plus")
    st.markdown("效果、成本和时延更均衡，适合常规解题、作文批改和主线 POC。")
with route_cols[2]:
    st.markdown("#### qwen3.7-max")
    st.markdown("用于复杂任务效果上界，适合 hardcase、多意图投诉和复杂主观题。")
with route_cols[3]:
    st.markdown("#### 后训练模型")
    st.markdown("客户有高质量数据后，可用 badcase 做 SFT/DPO 迭代，降低长期成本。")

st.subheader("逐模型对比")
model_summary = summarize(df, ["provider", "model_name"])
if not model_summary.empty:
    model_summary["适合场景"] = model_summary["model_name"].map(lambda m: ROUTE_FIT.get(m, ""))
    pass_label = "高标准通过率" if overview_mode_raw == "hard_challenge" else "通过率"
    display = model_summary.rename(columns={
        "provider": "模型提供方",
        "model_name": "模型路线",
        "sample_count": "样本数",
        "pass_rate": pass_label,
        "business_accuracy": "业务完成度",
        "style_consistency": "教育表达风格",
        "avg_latency_ms": "平均响应时间(ms)",
        "estimated_cost": "估算成本(元)",
        "safety_risk_count": "安全风险",
        "fallback_rate": "需人工兜底比例",
    })
    display = format_summary(display)
    st.dataframe(display, use_container_width=True, hide_index=True)
    st.caption("模型选型应该看逐模型表现，而不是把多个模型的准确率、通过率和时延简单平均。")

st.subheader("不同教育场景怎么选模型")
selected_model_names = list(df["model_name"].dropna().unique()) if not df.empty else models
st.dataframe(build_scenario_recommendations(selected_model_names), use_container_width=True, hide_index=True)

st.subheader("组合路由方案模拟")
if len(selected_model_names) >= 2:
    combo_df, combo_summary = build_combo_route(df, selected_model_names)
    st.info("这是基于路由策略的组合估算，不是多个模型简单平均。")
    if not combo_df.empty:
        st.metric("组合估算总成本", f"¥{combo_summary.get('total_cost', 0):.6f} 元")
        st.dataframe(combo_df, use_container_width=True, hide_index=True)
else:
    st.caption("同时选择两个以上模型后，会生成组合路由建议。")

st.subheader("按难度看风险分布")
difficulty_summary = summarize(df, ["difficulty"])
if not difficulty_summary.empty:
    pass_label = "高标准通过率" if overview_mode_raw == "hard_challenge" else "通过率"
    difficulty_display = difficulty_summary.rename(columns={
        "difficulty": "题目难度",
        "sample_count": "样本数",
        "pass_rate": pass_label,
        "business_accuracy": "业务完成度",
        "style_consistency": "教育表达风格",
        "avg_latency_ms": "平均响应时间(ms)",
        "estimated_cost": "估算成本(元)",
        "safety_risk_count": "安全风险",
        "fallback_rate": "需人工兜底比例",
    })
    difficulty_display["题目难度"] = difficulty_display["题目难度"].map(lambda x: DIFFICULTY_CN.get(x, x))
    st.dataframe(format_summary(difficulty_display), use_container_width=True, hide_index=True)

st.subheader("需要人工复核的边界样本")
bad_df = df[df["pass_or_fail"] == "fail"].copy()
if bad_df.empty:
    st.success("本轮暂未发现需要人工复核的边界样本。")
else:
    with st.expander(f"查看边界样本池（{len(bad_df)} 条）", expanded=False):
        st.caption("这里不是简单的失败样本列表，而是用于定位风险、优化提示词、沉淀后训练数据的样本池。")
        badcase_display_cols = {
            "model_name": "模型",
            "domain": "场景类型",
            "difficulty": "难度",
            "risk_type": "风险类型",
            "business_accuracy": "业务完成度",
            "style_consistency": "教育表达风格",
            "judge_model": "评审模型",
            "failure_reason": "为什么需要复核",
            "sa_recommendation": "SA 建议",
            "input": "学生输入",
            "expected": "参考答案",
            "rubric": "评分标准",
            "output": "模型回答",
            "judge_reasoning": "评审说明",
        }
        show_cols = list(badcase_display_cols.keys())
        compact = bad_df[show_cols].copy()
        compact = compact.rename(columns=badcase_display_cols)
        if "风险类型" in compact:
            compact["风险类型"] = compact["风险类型"].map(lambda x: RISK_TYPE_CN.get(x, x))
        if "场景类型" in compact:
            compact["场景类型"] = compact["场景类型"].map(lambda x: DOMAIN_CN.get(x, x))
        if "难度" in compact:
            compact["难度"] = compact["难度"].map(lambda x: DIFFICULTY_CN.get(x, x))
        if "为什么需要复核" in compact:
            compact["为什么需要复核"] = compact["为什么需要复核"].map(translate_failure_reason)
        for col in ["学生输入", "参考答案", "评分标准", "模型回答", "评审说明", "SA 建议"]:
            if col in compact:
                compact[col] = compact[col].map(lambda x: safe_text(x, 360))
        st.dataframe(compact, use_container_width=True, hide_index=True)

        selected = st.selectbox(
            "查看单条边界样本详情",
            bad_df.index,
            format_func=lambda idx: f"{bad_df.loc[idx, 'model_name']} | {RISK_TYPE_CN.get(bad_df.loc[idx, 'risk_type'], bad_df.loc[idx, 'risk_type'])} | {safe_text(bad_df.loc[idx, 'input'], 42)}",
        )
        item = bad_df.loc[selected]
        left, right = st.columns(2)
        with left:
            st.markdown("**学生输入**")
            st.write(item["input"])
            st.markdown("**参考答案 / 评分标准**")
            st.write(item["expected"])
            st.json(json.loads(item["rubric"]))
        with right:
            st.markdown("**模型回答**")
            st.write(item["output"])
            st.markdown("**评审说明**")
            st.write(item["judge_reasoning"])
            st.markdown("**SA 建议**")
            st.warning(item["sa_recommendation"])

st.subheader("下一步 POC 建议")
for line in build_sa_summary(df, evaluation_mode):
    st.markdown(f"- {line}")

st.subheader("数据导出")
csv_bytes = df.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
st.download_button("下载评测数据 (CSV)", data=csv_bytes, file_name="eduai_trace_export.csv", mime="text/csv")
st.caption(f"详细报告文件：Markdown: {report.get('markdown', '')} | HTML: {report.get('html', '')} | CSV: {report.get('csv', '')}")
