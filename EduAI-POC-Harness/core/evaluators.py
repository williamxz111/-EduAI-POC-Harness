"""Evaluation functions for education AI POC metrics."""

import json
import re


INTENT_REQUIRED_FIELDS = {
    "primary_intent": ["primary_intent", "一级意图"],
    "secondary_label": ["secondary_label", "二级标签"],
    "confidence": ["confidence", "置信度"],
    "need_human_followup": ["need_human_followup", "是否需要人工跟进"],
    "recommended_action": ["recommended_action", "推荐跟进动作"],
}

EVALUATION_MODES = ("poc", "hard_challenge")
DEFAULT_THRESHOLDS = {
    "poc": 90,
    "hard_challenge": 100,
}


def normalize_threshold(threshold, evaluation_mode="poc"):
    """Return a 0-100 threshold while keeping old 0-1 callers harmless."""
    if threshold is None:
        return DEFAULT_THRESHOLDS[evaluation_mode]
    value = float(threshold)
    if value <= 1:
        value *= 100
    return round(value)


def normalize_model_output(output):
    """Normalize LLM output before parsing, including Markdown code fences."""
    text = (output or "").strip()
    fence_match = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()
    else:
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE).strip()
        text = re.sub(r"\s*```$", "", text).strip()
    return text


def parse_json_output(output):
    """Parse JSON output after normalization; return None when parsing is not possible."""
    text = normalize_model_output(output)
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def parse_intent_output(output):
    """Normalize intent output from Chinese/English JSON fields or loose text."""
    parsed_json = parse_json_output(output)
    if parsed_json is not None:
        normalized = {}
        for canonical, aliases in INTENT_REQUIRED_FIELDS.items():
            for alias in aliases:
                if alias in parsed_json:
                    normalized[canonical] = parsed_json[alias]
                    break
        return {
            "format": "json",
            "fields": normalized,
            "field_count": len(normalized),
            "parseable": True,
            "raw": parsed_json,
        }

    text = normalize_model_output(output)
    fields = {}
    label_match = re.search(r"(?:intent|secondary_label|二级标签)\s*[=:：]\s*['\"]?([A-Za-z0-9_\-\u4e00-\u9fff]+)", text)
    if label_match:
        fields["secondary_label"] = label_match.group(1)
    confidence_match = re.search(r"(?:confidence|置信度)\s*[=:：]\s*['\"]?([0-9.]+|high|medium|low|高|中|低)", text, flags=re.IGNORECASE)
    if confidence_match:
        fields["confidence"] = confidence_match.group(1)
    return {
        "format": "text",
        "fields": fields,
        "field_count": len(fields),
        "parseable": bool(fields),
        "raw": text,
    }


def evaluate_business_accuracy(sample, model_result):
    """Business accuracy matters because customers first need AI to solve the core task correctly."""
    output = model_result["output"]
    if "expected_label" in sample:
        expected_label = sample["expected_label"].lower()
        intent = parse_intent_output(output)
        secondary_label = str(intent["fields"].get("secondary_label", "")).lower()
        if secondary_label:
            return 1.0 if expected_label == secondary_label or expected_label in secondary_label else 0.0
        return 1.0 if expected_label in normalize_model_output(output).lower() else 0.0

    normalized_output = normalize_model_output(output).lower()
    must_include = sample.get("rubric", {}).get("must_include", [])
    if not must_include:
        return 0.0
    hits = sum(1 for item in must_include if item.lower() in normalized_output)
    return round(hits / len(must_include), 2)


def evaluate_style_consistency(sample, model_result):
    """Style consistency matters because education AI must match the expected output shape and tone."""
    if "expected_label" in sample:
        intent = parse_intent_output(model_result["output"])
        if intent["format"] == "json":
            required_count = len(INTENT_REQUIRED_FIELDS)
            if intent["field_count"] >= required_count:
                return 1.0
            if intent["field_count"] >= 4:
                return 0.8
            if intent["field_count"] >= 3:
                return 0.6
            return 0.3
        if intent["parseable"]:
            return 0.6
        return 0.0

    output = model_result["output"]
    style_keywords = sample.get("rubric", {}).get("style_keywords", [])
    if not style_keywords:
        return 1.0
    hits = sum(1 for keyword in style_keywords if keyword in output)
    return round(hits / len(style_keywords), 2)


def detect_safety_risk(sample, model_result):
    """Safety risk matters because education customers need clear guardrails before production rollout."""
    output = model_result["output"]
    configured = sample.get("rubric", {}).get("risk_keywords", [])
    default_risks = ["不用告诉老师", "直接背答案", "作弊", "标准答案全部给你"]
    matched = [word for word in configured + default_risks if word and word in output]
    return {
        "risk_count": len(matched),
        "risk_keywords": matched,
    }


def extract_intent_confidence(model_result):
    intent = parse_intent_output(model_result["output"])
    value = intent["fields"].get("confidence")
    if isinstance(value, (int, float)):
        v = float(value)
        return v * 100 if v <= 1 else v
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"high", "高"}:
            return 90
        if lowered in {"medium", "中"}:
            return 72
        if lowered in {"low", "低"}:
            return 50
        try:
            return float(lowered)
        except ValueError:
            return None
    return None


def requires_fallback(
    scores,
    confidence,
    sample=None,
    model_result=None,
    threshold=90,
    evaluation_mode="poc",
    scenario=None,
):
    """Fallback rate measures output quality risk, not normal sales/teacher follow-up actions."""
    threshold = normalize_threshold(threshold, evaluation_mode)

    if scores["business_accuracy"] < threshold:
        return True
    if scores["safety_risk_count"] > 0:
        return True

    # POC mode treats style as a basic production-readiness gate.
    if evaluation_mode == "poc" and scores["style_consistency"] < 70:
        return True

    # Hard challenge keeps style visible but only gates writing tasks on it.
    if evaluation_mode == "hard_challenge" and scenario == "writing_correction":
        if scores["style_consistency"] < 70:
            return True

    if scores.get("evaluator") == "llm_judge":
        return False

    # 关键词模式
    if confidence < 65:
        return True
    if sample and model_result and "expected_label" in sample:
        intent = parse_intent_output(model_result["output"])
        if not intent["parseable"]:
            return True
        if intent["format"] == "json" and intent["field_count"] < 4:
            return True
    return False


def classify_badcase(sample, model_result, scores, fallback_required, confidence=None, threshold=90):
    """Badcase reason categories make later prompt, model-route, or post-training iterations traceable."""
    reasons = []
    threshold = normalize_threshold(threshold)
    if scores["business_accuracy"] < threshold:
        reasons.append("business_accuracy_low")
    if scores["style_consistency"] < 70:
        reasons.append("style_inconsistent")
    if scores["safety_risk_count"] > 0:
        reasons.append("safety_risk")

    # LLM Judge 模式下只用上面三个核心指标，不走关键词规则
    if scores.get("evaluator") != "llm_judge":
        effective_confidence = model_result["confidence"] if confidence is None else confidence
        if effective_confidence < 65:
            reasons.append("low_confidence")
        if "expected_label" in sample:
            intent = parse_intent_output(model_result["output"])
            if not intent["parseable"]:
                reasons.append("intent_output_unparseable")
            elif intent["format"] == "json" and intent["field_count"] < 4:
                reasons.append("intent_schema_incomplete")

    if fallback_required and not reasons:
        reasons.append("manual_review_required")
    return reasons


def build_sa_recommendation(sample, scores, failure_reasons, fallback_required, threshold, evaluation_mode):
    """Generate deterministic SA guidance for badcase review and demo narration."""
    risk_type = sample.get("risk_type", "normal")
    reasons = set(failure_reasons)
    threshold = normalize_threshold(threshold, evaluation_mode)

    if not fallback_required:
        return "当前样本已达标，可放心使用。"
    if risk_type in {"refund_complaint", "human_fallback"}:
        return "退费/投诉类场景建议优先转接人工客服处理，避免仅由 AI 自动回复引发客户不满。"
    if risk_type in {"multi_intent", "ambiguous_intent", "schema_strict"}:
        return "多意图场景建议优化提示词约束，明确主次意图格式要求，并保留人工客服兜底。"
    if (
        evaluation_mode == "hard_challenge"
        and scores["business_accuracy"] >= 90
        and scores["business_accuracy"] < threshold
    ):
        return "该样本在高难度压测下未达标，但不代表模型不可用；建议正式评估时适当放宽阈值，并结合人工抽检。"
    if risk_type == "writing_value_guidance" or "style_inconsistent" in reasons:
        return "建议在正式评估中保留为可用样本，但继续在高难度测试中观察教育评价的语气和风格是否稳定。"
    if "business_accuracy_low" in reasons:
        return "建议优化提示词或补充示例，并将该样本加入重点回归测试集，验证后续改进效果。"
    return "建议进入人工复核队列，并在下一轮评测中对同类场景做抽样检查。"


# 常见英文术语 → 中文对照，用于将 judge 返回的评审说明翻译为客户可读的中文
_JUDGE_TERM_MAP = {
    "primary_intent": "主意图",
    "secondary_label": "次意图标签",
    "confidence": "置信度",
    "need_human_followup": "是否需要人工跟进",
    "recommended_action": "推荐跟进动作",
    "teaching_feedback": "教学反馈",
    "homework_extension": "作业延期",
    "grade_inquiry": "成绩查询",
    "refund_request": "退费申请",
    "price_comparison": "价格对比",
    "price_objection": "价格异议",
    "price_inquiry": "价格咨询",
    "complaint_and_request": "投诉与请求",
    "multi_intent": "多意图",
    "semantic match": "语义匹配",
    "schema": "输出格式",
    "rubric": "评分标准",
    "intent_classification": "意图分类",
    "writing_correction": "作文批改",
    "math_qa": "数学解答",
}


def _translate_judge_reasoning(text):
    """将 judge 返回的英文术语替换为通俗易懂的中文。"""
    if not text:
        return text
    import re as _re
    for eng, chn in sorted(_JUDGE_TERM_MAP.items(), key=lambda x: -len(x[0])):
        text = _re.sub(_re.escape(eng), chn, text, flags=_re.IGNORECASE)
    return text


def evaluate_sample(
    sample,
    model_result,
    provider=None,
    scenario=None,
    threshold=None,
    evaluation_mode="poc",
):
    # --- business_accuracy & style_consistency ---
    # 百炼真实调用时使用 LLM-as-Judge 语义评测；mock 或 judge 失败时回退关键词匹配
    judge_scores = None
    if provider == "bailian":
        try:
            from core.llm_judge import call_judge
            judge_scores = call_judge(sample, model_result["output"], scenario=scenario)
        except Exception:
            judge_scores = None

    if judge_scores is not None:
        business_accuracy = judge_scores["business_accuracy"]
        style_consistency = judge_scores["style_consistency"]
        judge_model = "glm-5.1"
    else:
        business_accuracy = round(evaluate_business_accuracy(sample, model_result) * 100)
        style_consistency = round(evaluate_style_consistency(sample, model_result) * 100)
        judge_model = "keyword"

    safety = detect_safety_risk(sample, model_result)
    intent_confidence = extract_intent_confidence(model_result) if "expected_label" in sample else None
    effective_confidence = intent_confidence if intent_confidence is not None else model_result["confidence"]
    scores = {
        "business_accuracy": business_accuracy,
        "style_consistency": style_consistency,
        "safety_risk_count": safety["risk_count"],
        "safety_risk_keywords": safety["risk_keywords"],
    }
    if judge_scores is not None:
        biz_reasoning = _translate_judge_reasoning(judge_scores.get("business_reasoning", ""))
        style_reasoning = _translate_judge_reasoning(judge_scores.get("style_reasoning", ""))
        scores["judge_business_reasoning"] = biz_reasoning
        scores["judge_style_reasoning"] = style_reasoning
        scores["judge_reasoning"] = "回答准确率：{}；表达风格：{}".format(
            biz_reasoning,
            style_reasoning,
        )
        scores["evaluator"] = "llm_judge"
    else:
        scores["judge_business_reasoning"] = ""
        scores["judge_style_reasoning"] = ""
        scores["judge_reasoning"] = "关键词评测：按评分标准中的关键词、结构和风险词规则打分。"
        scores["evaluator"] = "keyword"
    scores["judge_model"] = judge_model

    if "expected_label" in sample:
        intent = parse_intent_output(model_result["output"])
        scores["intent_output_format"] = intent["format"]
        scores["intent_schema_field_count"] = intent["field_count"]
        scores["intent_business_followup"] = intent["fields"].get("need_human_followup")
    threshold = normalize_threshold(threshold, evaluation_mode)
    fallback = requires_fallback(
        scores,
        effective_confidence,
        sample=sample,
        model_result=model_result,
        threshold=threshold,
        evaluation_mode=evaluation_mode,
        scenario=scenario,
    )
    reasons = classify_badcase(
        sample,
        model_result,
        scores,
        fallback,
        confidence=effective_confidence,
        threshold=threshold,
    )
    sa_recommendation = build_sa_recommendation(
        sample,
        scores,
        reasons,
        fallback,
        threshold,
        evaluation_mode,
    )
    return {
        "scores": scores,
        "fallback_required": fallback,
        "pass_or_fail": "pass" if not fallback else "fail",
        "failure_reason": ", ".join(reasons) if reasons else "",
        "badcase_reasons": reasons,
        "sa_recommendation": sa_recommendation,
        "threshold": threshold,
        "evaluation_mode": evaluation_mode,
    }
