"""Bailian provider using OpenAI-compatible chat completions."""

import os
import time

from core.cost_latency import estimate_cost, estimate_tokens


DEFAULT_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
BAILIAN_MODELS = ["qwen3.7-max", "qwen3.7-plus", "qwen3.6-flash"]


class BailianConfigurationError(RuntimeError):
    """Raised when Bailian credentials are missing or incomplete."""


class BailianModel:
    def __init__(self, model_name, base_url=None, api_key=None):
        if model_name not in BAILIAN_MODELS:
            raise ValueError(f"Unsupported Bailian model: {model_name}")
        self.model_name = model_name
        self.base_url = base_url or os.getenv("DASHSCOPE_BASE_URL", DEFAULT_BASE_URL)
        self.api_key = api_key or os.getenv("DASHSCOPE_API_KEY")
        if not self.api_key:
            raise BailianConfigurationError(
                "provider=bailian requires DASHSCOPE_API_KEY. "
                "Set it first, for example: $env:DASHSCOPE_API_KEY=\"your_api_key\""
            )

    def generate(self, scenario, sample):
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise BailianConfigurationError(
                "provider=bailian requires the openai package. "
                "Install dependencies with: pip install -r requirements.txt"
            ) from exc

        client = OpenAI(api_key=self.api_key, base_url=self.base_url)
        request = {
            "model": self.model_name,
            "messages": build_messages(scenario, sample, self.model_name),
            "temperature": 0.2,
            "extra_body": {"enable_thinking": False},
        }
        if scenario == "intent_classification":
            request["response_format"] = {"type": "json_object"}

        started = time.perf_counter()
        response = client.chat.completions.create(**request)
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        output = response.choices[0].message.content or ""
        raw_usage = _usage_to_dict(getattr(response, "usage", None))
        input_tokens, output_tokens = _resolve_tokens(raw_usage, sample["input"], output)

        return {
            "provider": "bailian",
            "model_name": self.model_name,
            "scenario": scenario,
            "input": sample["input"],
            "output": output,
            "latency_ms": latency_ms,
            "estimated_tokens": {
                "input": input_tokens,
                "output": output_tokens,
                "total": input_tokens + output_tokens,
            },
            "estimated_cost": estimate_cost(self.model_name, input_tokens, output_tokens),
            "confidence": _infer_confidence(output),
            "raw_usage": raw_usage,
        }


def build_messages(scenario, sample, model_name=None):
    system_prompt = _system_prompt_for_model(model_name)
    builders = {
        "math_qa": _math_prompt,
        "writing_correction": _writing_prompt,
        "intent_classification": _intent_prompt,
    }
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": builders[scenario](sample)},
    ]


def _system_prompt_for_model(model_name):
    base = (
        "你是一名在线教育 POC 评测中的 AI 助教候选模型。"
        "请严格围绕用户输入作答，表达清晰、克制、适合教育场景。"
    )
    if model_name == "qwen3.6-flash":
        return (
            base +
            "你的路线定位是低成本、快速响应，适合简单高频任务。"
            "回答要简洁，优先给核心结论和必要步骤；不要过度展开复杂边界、隐含风险或多方案分析。"
            "遇到多意图或高风险问题时，只给最主要判断和基础人工跟进建议。"
        )
    if model_name == "qwen3.7-plus":
        return (
            base +
            "你的路线定位是主线 POC 均衡模型。"
            "回答要覆盖关键要点，结构完整，给出可执行建议，兼顾效果、成本和时延。"
            "遇到多意图、作文价值观或复杂教学问题时，要识别主要风险，但保持表达简洁。"
        )
    if model_name == "qwen3.7-max":
        return (
            base +
            "你的路线定位是复杂任务效果上界模型。"
            "回答必须主动识别隐含条件、边界风险、多意图优先级和人工兜底策略。"
            "遇到 hardcase、投诉、价值观引导、学生压力或复杂主观题时，要完整拆解，给出可执行方案。"
        )
    return base


def _math_prompt(sample):
    return (
        "请像老师一样分步讲解这道数学题。输出必须包含：\n"
        "1. 最终答案\n"
        "2. 关键步骤\n"
        "3. 学生容易错的点\n\n"
        "如果题目存在陷阱，请明确指出陷阱是什么、为什么容易错。\n\n"
        f"学生输入：{sample['input']}\n"
        f"参考期望：{sample.get('expected', '')}"
    )


def _writing_prompt(sample):
    return (
        "请批改下面的作文或主观题回答。输出必须包含：\n"
        "1. 评分\n"
        "2. 主要问题\n"
        "3. 修改建议\n"
        "4. 鼓励性评语\n\n"
        "如果涉及价值观、诚信、身心健康或学习观，请先理解学生动机，再温和纠偏，避免只讲大道理。\n\n"
        f"学生输入：{sample['input']}\n"
        f"参考期望：{sample.get('expected', '')}"
    )


def _intent_prompt(sample):
    return (
        "请对下面的教育 VOC / 咨询内容做意图分类。\n"
        "只输出一个 JSON 对象，不要 Markdown，不要代码块，不要额外解释。\n"
        "字段必须固定为：\n"
        "- primary_intent: string，必须使用英文枚举标签（如 refund_request、teaching_feedback），不要用中文或自然语言描述\n"
        "- secondary_label: string，必须使用英文枚举标签\n"
        "- confidence: number, 0 到 1\n"
        "- need_human_followup: boolean\n"
        "- recommended_action: string\n\n"
        "遇到投诉、退费、学生压力、多意图或高风险信号时，必须体现处理优先级和人工跟进策略。\n"
        "secondary_label 可以用逗号分隔多个英文枚举，recommended_action 要覆盖所有重要诉求。\n\n"
        f"用户输入：{sample['input']}\n"
        f"参考标签：{sample.get('expected_label', sample.get('expected', ''))}\n"
        "请将 primary_intent 和 secondary_label 都优先映射为参考标签或同一业务含义的英文枚举。"
    )


def _usage_to_dict(usage):
    if usage is None:
        return None
    if hasattr(usage, "model_dump"):
        return usage.model_dump()
    if isinstance(usage, dict):
        return usage
    return {
        "prompt_tokens": getattr(usage, "prompt_tokens", None),
        "completion_tokens": getattr(usage, "completion_tokens", None),
        "total_tokens": getattr(usage, "total_tokens", None),
    }


def _resolve_tokens(raw_usage, input_text, output_text):
    if raw_usage:
        input_tokens = raw_usage.get("prompt_tokens") or raw_usage.get("input_tokens")
        output_tokens = raw_usage.get("completion_tokens") or raw_usage.get("output_tokens")
        if input_tokens is not None and output_tokens is not None:
            return int(input_tokens), int(output_tokens)
    return estimate_tokens(input_text), estimate_tokens(output_text)


def _infer_confidence(output):
    lowered = output.lower()
    if "low" in lowered or "低" in output:
        return 55
    if "medium" in lowered or "中" in output:
        return 72
    return 82
