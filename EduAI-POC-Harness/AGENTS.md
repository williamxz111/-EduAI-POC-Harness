# EduAI POC Harness Agent Notes

## Project Shape

EduAI-POC-Harness is a Streamlit + CLI evaluation harness for online-education model POCs. Keep the core split intact:

- `core/` owns provider calls, scoring, judge fallback, trace writing, cost/latency estimates, and report generation.
- `scenarios/education_basic/` owns scenario loading and evaluation orchestration.
- `datasets/` contains JSONL evaluation samples.
- `specs/` is the project documentation layer for specs, metrics, and demo scripts.
- `reports/` and `traces/` are generated outputs; update them only when intentionally rerunning evaluations.

## Guardrails

- Do not treat mock scores as real model quality. Mock mode is for deterministic workflow and dashboard validation.
- For `provider=bailian`, always keep a small `--limit` during tests or demos unless the user explicitly asks for a broader paid run. The CLI defaults to `--limit 1` when none is provided.
- Keep POC and hard-challenge semantics separate:
  - `poc` defaults to threshold 90 and gates on business accuracy, style >= 70, and zero safety risks.
  - `hard_challenge` defaults to threshold 100, gates on business accuracy and zero safety risks, and only gates style for `writing_correction`.
- Dashboard copy should avoid a single averaged multi-model POC conclusion. Use per-model comparison, scenario routing, badcase drill-down, and SA recommendations.
- CLI/report code may still emit a report-level heuristic conclusion for generated reports; document it as report output, not as the dashboard decision model.

## Commands

```powershell
pytest
python run_eval.py --evaluation-mode poc --provider mock
python run_eval.py --evaluation-mode hard_challenge --provider mock
streamlit run app.py
```

Real Bailian smoke test:

```powershell
$env:DASHSCOPE_API_KEY="your_api_key"
python run_eval.py --provider bailian --evaluation-mode hard_challenge --scenario hard_challenge --model qwen3.7-plus --limit 1
```

## Documentation Hygiene

- Keep `README.md` as the user-facing project overview and quickstart.
- Keep `specs/spec.md` as the detailed product/technical spec.
- Keep `specs/poc_metrics.md` as the metric source of truth.
- Keep `specs/demo_script.md` aligned with the current implemented demo, not earlier roadmap language.
- `scenarios/educoder/README.md` is only a placeholder; do not imply EduCoder execution or sandbox grading is implemented.
