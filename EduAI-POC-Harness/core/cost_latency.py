"""Mock cost and latency helpers for education AI POC comparison."""

MODEL_PROFILES = {
    "qwen_flash_mock": {
        "display_name": "Qwen Flash Mock",
        "latency_base_ms": 420,
        "latency_per_token_ms": 2.0,
        "input_cost_per_1k": 0.0004,
        "output_cost_per_1k": 0.0008,
        "confidence_base": 68,
    },
    "qwen_32b_mock": {
        "display_name": "Qwen 32B Mock",
        "latency_base_ms": 1150,
        "latency_per_token_ms": 4.5,
        "input_cost_per_1k": 0.0025,
        "output_cost_per_1k": 0.0060,
        "confidence_base": 86,
    },
    "finetuned_8b_mock": {
        "display_name": "模拟教育场景后训练小模型路线",
        "latency_base_ms": 650,
        "latency_per_token_ms": 2.4,
        "input_cost_per_1k": 0.0008,
        "output_cost_per_1k": 0.0016,
        "confidence_base": 84,
    },
}

BAILIAN_MODEL_PROFILES = {
    "qwen3.7-max": {
        "display_name": "Qwen3.7 Max Bailian",
        "route_note": "用于建立复杂任务效果上界，但成本较高。",
        "input_cost_per_1k": 0.012,
        "output_cost_per_1k": 0.036,
    },
    "qwen3.7-plus": {
        "display_name": "Qwen3.7 Plus Bailian",
        "route_note": "用于 POC 主推均衡路线。",
        "input_cost_per_1k": 0.004,
        "output_cost_per_1k": 0.012,
    },
    "qwen3.6-flash": {
        "display_name": "Qwen3.6 Flash Bailian",
        "route_note": "用于验证低成本高并发场景。",
        "input_cost_per_1k": 0.0006,
        "output_cost_per_1k": 0.0018,
    },
}


def estimate_tokens(text):
    """Estimate tokens with a simple character-based heuristic for demos."""
    if not text:
        return 0
    return max(1, len(text) // 2)


def estimate_latency_ms(model_name, input_tokens, output_tokens):
    """Estimate latency so SA demos can compare model routes before real API data exists."""
    profile = MODEL_PROFILES[model_name]
    total_tokens = input_tokens + output_tokens
    return round(profile["latency_base_ms"] + total_tokens * profile["latency_per_token_ms"], 2)


def estimate_cost(model_name, input_tokens, output_tokens):
    """Estimate cost because education scenarios are high-frequency and price-sensitive."""
    profile = MODEL_PROFILES.get(model_name) or BAILIAN_MODEL_PROFILES[model_name]
    input_cost = input_tokens / 1000 * profile["input_cost_per_1k"]
    output_cost = output_tokens / 1000 * profile["output_cost_per_1k"]
    return round(input_cost + output_cost, 6)


def estimate_confidence(model_name, passed, sample_index):
    """Return deterministic mock confidence (0-100) for fallback-rate demonstrations."""
    profile = MODEL_PROFILES[model_name]
    delta = 8 if passed else -18
    small_variation = (sample_index % 3) * 2
    base = profile["confidence_base"]
    return round(min(96, max(35, base + delta - small_variation)))
