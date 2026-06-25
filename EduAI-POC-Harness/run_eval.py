"""CLI entrypoint for the EduAI POC Harness."""

import argparse
import sys

from core.evaluators import DEFAULT_THRESHOLDS
from core.model_gateway import available_models
from core.providers.bailian import BailianConfigurationError
from scenarios.education_basic.runner import available_scenarios, run_evaluation


def parse_args():
    parser = argparse.ArgumentParser(description="Run EduAI POC Harness evaluation.")
    parser.add_argument("--scenario", choices=available_scenarios(), help="Run one scenario only.")
    parser.add_argument("--provider", choices=["mock", "bailian"], default="mock", help="Model provider.")
    parser.add_argument("--evaluation-mode", choices=["poc", "hard_challenge"], default="poc", help="Evaluation mode.")
    parser.add_argument("--threshold", type=int, help="Override pass threshold. Defaults: poc=90, hard_challenge=100.")
    parser.add_argument("--model", choices=available_models() + ["all"], help="Run one model route only, or all.")
    parser.add_argument("--limit", type=int, help="Limit samples per scenario, useful for real API calls.")
    return parser.parse_args()


def main():
    args = parse_args()
    if args.limit is not None and args.limit <= 0:
        print("--limit must be a positive integer.", file=sys.stderr)
        return 2
    if args.provider == "bailian" and args.limit is None:
        args.limit = 1
        print("provider=bailian defaults to --limit 1 to avoid unexpected API cost.")

    try:
        result = run_evaluation(
            scenario=args.scenario,
            model=args.model,
            provider=args.provider,
            limit=args.limit,
            threshold=args.threshold if args.threshold is not None else DEFAULT_THRESHOLDS[args.evaluation_mode],
            evaluation_mode=args.evaluation_mode,
        )
    except BailianConfigurationError as exc:
        print(f"Bailian configuration error: {exc}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    report = result["report"]
    print("EduAI POC Harness evaluation completed.")
    print(f"Evaluation mode: {args.evaluation_mode}")
    print(f"Threshold: {args.threshold if args.threshold is not None else DEFAULT_THRESHOLDS[args.evaluation_mode]}")
    print("Trace: traces/latest_trace.jsonl")
    print(f"Markdown report: {report['markdown']}")
    print(f"HTML report: {report['html']}")
    print(f"CSV export: {report['csv']}")
    print(f"POC conclusion: {report['conclusion']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
