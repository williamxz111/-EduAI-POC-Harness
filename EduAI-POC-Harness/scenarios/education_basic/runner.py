"""Runner for first-phase education POC scenarios."""

import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from core.evaluators import DEFAULT_THRESHOLDS, EVALUATION_MODES, evaluate_sample, normalize_threshold
from core.model_gateway import ModelGateway, available_models, default_models, validate_model_for_provider
from core.report import generate_reports
from core.trace import TraceWriter


SCENARIOS = {
    "math_qa": Path("datasets/math_qa.jsonl"),
    "writing_correction": Path("datasets/writing_correction.jsonl"),
    "intent_classification": Path("datasets/intent_classification.jsonl"),
    "hard_challenge": Path("datasets/hard_challenge.jsonl"),
}


def available_scenarios():
    return list(SCENARIOS.keys())


def default_scenarios_for_mode(evaluation_mode):
    if evaluation_mode == "hard_challenge":
        return ["hard_challenge"]
    return ["math_qa", "writing_correction", "intent_classification"]


def load_dataset(scenario):
    path = SCENARIOS[scenario]
    samples = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                samples.append(json.loads(line))
    return samples


def run_evaluation(
    scenario=None,
    model=None,
    provider="mock",
    limit=None,
    threshold=None,
    evaluation_mode="poc",
):
    if evaluation_mode not in EVALUATION_MODES:
        raise ValueError(f"Unsupported evaluation_mode: {evaluation_mode}")
    threshold = normalize_threshold(
        DEFAULT_THRESHOLDS[evaluation_mode] if threshold is None else threshold,
        evaluation_mode,
    )
    scenarios = [scenario] if scenario else default_scenarios_for_mode(evaluation_mode)
    # "all" 表示跑该 provider 下的全部模型
    if model == "all":
        models = available_models(provider)
    elif isinstance(model, (list, tuple, set)):
        models = list(model)
    else:
        models = [model] if model else default_models(provider)

    trace_writer = TraceWriter()
    traces = []

    # 百炼真实调用时并行跑多模型，降低总时延
    use_parallel = provider == "bailian" and len(models) > 1

    for scenario_name in scenarios:
        if scenario_name not in SCENARIOS:
            raise ValueError(f"Unsupported scenario: {scenario_name}")
        samples = load_dataset(scenario_name)
        if limit is not None:
            samples = samples[:limit]

        # 校验所有模型
        for model_name in models:
            validate_model_for_provider(provider, model_name)

        if use_parallel:
            scenario_traces = _run_parallel(
                scenario_name, samples, models, provider, threshold, evaluation_mode
            )
        else:
            scenario_traces = _run_sequential(
                scenario_name, samples, models, provider, threshold, evaluation_mode
            )

        # 顺序写入 trace 文件
        for record in scenario_traces:
            trace_writer._write_record(record)
        traces.extend(scenario_traces)

    report = generate_reports(traces, evaluation_mode=evaluation_mode, threshold=threshold)
    return {
        "traces": traces,
        "report": report,
    }


def _process_one_sample(scenario_name, sample, model_name, provider, threshold=90, evaluation_mode="poc"):
    """单个样本的生成 + 评测，供并行调用。"""
    # hard_challenge 等混合场景按样本的 domain 字段分发 prompt/judge
    effective_scenario = sample.get("domain", scenario_name)
    gateway = ModelGateway(model_name, provider=provider)
    model_result = gateway.generate(effective_scenario, sample)
    evaluation = evaluate_sample(
        sample,
        model_result,
        provider=provider,
        scenario=effective_scenario,
        threshold=threshold,
        evaluation_mode=evaluation_mode,
    )
    record = _build_trace_record(scenario_name, sample, model_result, evaluation)
    record["domain"] = effective_scenario
    return record


def _run_parallel(scenario_name, samples, models, provider, threshold=90, evaluation_mode="poc"):
    """并行执行多模型 ×多样本。"""
    tasks = []
    with ThreadPoolExecutor(max_workers=min(len(models) * 2, 8)) as pool:
        for model_name in models:
            for sample in samples:
                future = pool.submit(
                    _process_one_sample,
                    scenario_name, sample, model_name, provider, threshold, evaluation_mode,
                )
                tasks.append(future)

        results = []
        for future in as_completed(tasks):
            results.append(future.result())
    return results


def _run_sequential(scenario_name, samples, models, provider, threshold=90, evaluation_mode="poc"):
    """顺序执行（mock 或单模型）。"""
    results = []
    for model_name in models:
        gateway = ModelGateway(model_name, provider=provider)
        for sample in samples:
            effective_scenario = sample.get("domain", scenario_name)
            model_result = gateway.generate(effective_scenario, sample)
            evaluation = evaluate_sample(
                sample,
                model_result,
                provider=provider,
                scenario=effective_scenario,
                threshold=threshold,
                evaluation_mode=evaluation_mode,
            )
            record = _build_trace_record(scenario_name, sample, model_result, evaluation)
            record["domain"] = effective_scenario
            results.append(record)
    return results


def _build_trace_record(scenario_name, sample, model_result, evaluation):
    """构建 trace 记录字典（不写文件，仅返回）。"""
    from uuid import uuid4
    return {
        "trace_id": str(uuid4()),
        "scenario": scenario_name,
        "provider": model_result.get("provider", "mock"),
        "model_name": model_result["model_name"],
        "input": sample["input"],
        "expected": sample.get("expected"),
        "rubric": sample.get("rubric", {}),
        "difficulty": sample.get("difficulty", "medium"),
        "risk_type": sample.get("risk_type", "normal"),
        "output": model_result["output"],
        "scores": evaluation["scores"],
        "evaluator": evaluation["scores"].get("evaluator", "keyword"),
        "judge_model": evaluation["scores"].get("judge_model", ""),
        "judge_reasoning": evaluation["scores"].get("judge_reasoning", ""),
        "threshold": evaluation["threshold"],
        "evaluation_mode": evaluation["evaluation_mode"],
        "pass_or_fail": evaluation["pass_or_fail"],
        "failure_reason": evaluation["failure_reason"],
        "fallback_required": evaluation["fallback_required"],
        "sa_recommendation": evaluation["sa_recommendation"],
        "latency_ms": model_result["latency_ms"],
        "raw_usage": model_result.get("raw_usage"),
        "estimated_cost": model_result["estimated_cost"],
    }
