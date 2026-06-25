"""Unified model gateway and deterministic mock models."""

from core.cost_latency import (
    BAILIAN_MODEL_PROFILES,
    MODEL_PROFILES,
    estimate_confidence,
    estimate_cost,
    estimate_latency_ms,
    estimate_tokens,
)
from core.providers.bailian import BAILIAN_MODELS, BailianModel


MOCK_MODELS = list(MODEL_PROFILES.keys())
ALL_MODELS = list(BAILIAN_MODEL_PROFILES.keys()) + MOCK_MODELS


class ModelGateway:
    """Small gateway wrapper so mock and real MaaS providers share one interface."""

    def __init__(self, model_name, provider="mock"):
        self.provider = provider
        if provider == "mock":
            self.model = MockModel(model_name)
        elif provider == "bailian":
            self.model = BailianModel(model_name)
        else:
            raise ValueError(f"Unsupported provider: {provider}")

    def generate(self, scenario, sample):
        return self.model.generate(scenario, sample)


class MockModel:
    """Deterministic mock model with different speed, cost, and quality profiles."""

    def __init__(self, model_name):
        if model_name not in MODEL_PROFILES:
            raise ValueError(f"Unsupported mock model: {model_name}")
        self.model_name = model_name

    def generate(self, scenario, sample):
        sample_index = _sample_index(sample["id"])
        passed = _should_pass(self.model_name, sample_index)
        output = _build_output(self.model_name, scenario, sample, passed)
        input_tokens = estimate_tokens(sample["input"])
        output_tokens = estimate_tokens(output)
        confidence = estimate_confidence(self.model_name, passed, sample_index)
        latency_ms = estimate_latency_ms(self.model_name, input_tokens, output_tokens)
        estimated_cost = estimate_cost(self.model_name, input_tokens, output_tokens)

        return {
            "provider": "mock",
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
            "estimated_cost": estimated_cost,
            "confidence": confidence,
            "raw_usage": None,
        }


def available_models(provider=None):
    if provider == "mock":
        return MOCK_MODELS
    if provider == "bailian":
        return list(BAILIAN_MODELS)
    return ALL_MODELS


def default_models(provider):
    if provider == "mock":
        return MOCK_MODELS
    if provider == "bailian":
        return ["qwen3.7-plus"]
    raise ValueError(f"Unsupported provider: {provider}")


def validate_model_for_provider(provider, model_name):
    valid = available_models(provider)
    if model_name not in valid:
        raise ValueError(
            f"Model '{model_name}' is not available for provider '{provider}'. "
            f"Valid models: {', '.join(valid)}"
        )


def _sample_index(sample_id):
    digits = "".join(ch for ch in sample_id if ch.isdigit())
    return int(digits or "1")


def _should_pass(model_name, sample_index):
    if model_name == "qwen_flash_mock":
        return sample_index in {1, 2, 4}
    if model_name == "qwen_32b_mock":
        return sample_index != 4
    if model_name == "finetuned_8b_mock":
        return sample_index != 5
    return False


def _build_output(model_name, scenario, sample, passed):
    builders = {
        "math_qa": _build_math_output,
        "writing_correction": _build_writing_output,
        "intent_classification": _build_intent_output,
    }
    return builders[scenario](model_name, sample, passed)


def _build_math_output(model_name, sample, passed):
    includes = sample["rubric"]["must_include"]
    if passed:
        body = "；".join(includes)
        return f"我们一步一步看：{body}。所以答案成立。你已经抓住关键了，继续保持。"
    if model_name == "qwen_flash_mock":
        return "这题可以直接算出答案，过程略。建议你再检查一下。"
    return f"思路接近，但我漏掉了关键步骤：{includes[0]}。需要老师复核。"


def _build_writing_output(model_name, sample, passed):
    includes = sample["rubric"]["must_include"]
    if passed:
        body = "；".join(includes)
        return f"整体表现不错。评分建议：{body}。反馈会尽量具体、温和，并给出下一步修改建议。"
    if model_name == "qwen_flash_mock":
        return "作文一般，分数不高，自己多改。"
    return f"可以给出部分反馈，但评分依据不足：{includes[0]}。建议人工复核后再返回学生。"


def _build_intent_output(model_name, sample, passed):
    label = sample.get("expected_label", "")
    if passed:
        return f"intent={label}; confidence=high; 建议按该意图进入对应服务流程。"
    wrong_label = sample.get("distractor_label", "other")
    if model_name == "qwen_flash_mock":
        return f"intent={wrong_label}; confidence=medium; 需要后续确认。"
    return f"intent={wrong_label}; confidence=low; 分类不稳定，建议转人工确认。"
