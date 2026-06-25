"""Trace writer for per-sample POC evidence."""

import json
from pathlib import Path
from uuid import uuid4


class TraceWriter:
    def __init__(self, path="traces/latest_trace.jsonl"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("", encoding="utf-8")

    def write(self, scenario, sample, model_result, evaluation):
        record = {
            "trace_id": str(uuid4()),
            "scenario": scenario,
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
            "threshold": evaluation.get("threshold"),
            "evaluation_mode": evaluation.get("evaluation_mode"),
            "pass_or_fail": evaluation["pass_or_fail"],
            "failure_reason": evaluation["failure_reason"],
            "fallback_required": evaluation["fallback_required"],
            "sa_recommendation": evaluation.get("sa_recommendation", ""),
            "latency_ms": model_result["latency_ms"],
            "raw_usage": model_result.get("raw_usage"),
            "estimated_cost": model_result["estimated_cost"],
        }
        self._write_record(record)
        return record

    def _write_record(self, record):
        """直接写入一条已构建好的 trace 记录。"""
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
