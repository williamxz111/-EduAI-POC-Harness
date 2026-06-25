# EduAI-POC-Harness

EduAI-POC-Harness 是一个面向在线教育客户的大模型 POC 评测工作台。它不是为了展示一次漂亮的模型回答，而是帮助解决方案架构师从客户决策视角评估：不同 Qwen/MaaS 模型路线在效果、成本、时延、安全、人工兜底和 badcase 上是否具备进入下一阶段 POC 或真实试点的条件。

这份 README 可以作为项目的主规格说明。项目开发按这里的目标拆解：先跑通可解释的评测闭环，再接入真实模型小样本验证，最后把结果整理成 SA 能和客户沟通的 Dashboard。

## 项目要解决的问题

教育 AI Demo 很容易在几个样例上表现不错，但客户真正关心的是：

- AI 老师、作文批改、VOC 分类这些核心任务能不能稳定做对。
- 延迟和成本是否能支撑高频教育场景。
- 模型出错时是否有人工兜底，而不是直接进入生产风险。
- badcase 能不能沉淀为回归集，支撑 prompt、schema、模型路线或后训练迭代。
- 是否值得继续投入下一阶段客户 POC。

所以本项目把“模型输出”放进一个更完整的 POC 框架里：场景数据、模型调用、judge 评分、trace、report、CSV、Dashboard、badcase drill-down 和 SA 建议。

## 当前能力

### 模型与 provider

- `provider=mock`： deterministic mock 模型，用于验证评测闭环和演示模型路线差异。
- `provider=bailian`：真实百炼/Qwen API，小样本调用验证。
- 支持模型路线：
  - `qwen3.7-max`：复杂任务效果上界，但成本较高。
  - `qwen3.7-plus`：POC 主推均衡路线。
  - `qwen3.6-flash`：高并发低成本路线。
  - `finetuned_8b_mock`：模拟后训练小模型路线。
  - `qwen_32b_mock`、`qwen_flash_mock`：历史 mock 对照路线。

### 教育场景

- `math_qa`：数学解题讲解。
- `writing_correction`：作文和主观题批改。
- `intent_classification`：教育 VOC / 咨询意图分类。
- `hard_challenge`：6 条 hardcase，用于压测复杂推理、价值观引导、多意图投诉、主次诉求和 schema 稳定性。
- `educoder`：预留为后续 AI Coding 实训助教场景插件。

### 评测与产物

- mock 模式使用规则化 evaluator。
- bailian 模式调用 `glm-5.1` 做 LLM-as-Judge，失败时回退规则 evaluator。
- trace 中保留输入、输出、expected、rubric、difficulty、risk_type、business_accuracy、style_consistency、judge_reasoning、judge_model、threshold、evaluation_mode、failure_reason、fallback_required、SA 建议、成本和时延。
- 输出：
  - `traces/latest_trace.jsonl`
  - `reports/latest_report.md`
  - `reports/latest_report.html`
  - `reports/latest_trace_export.csv`

CLI/report 层会在 `reports/latest_report.md` 中生成一个报告级启发式 POC 结论，便于离线交付；Dashboard 层刻意不展示多模型平均后的整体结论，而是用逐模型对比、场景推荐矩阵、组合路由建议和 badcase drill-down 支撑决策。

## 两层评测模式

项目区分 POC 初筛和上线前风险压测，避免把两件事混成一个“平均分”。

### POC 模式

`poc` 模式用于客户正式 POC 初筛，默认阈值为 90 分。目标是判断模型路线是否适合进入下一阶段 POC。

通过逻辑：

- `business_accuracy >= threshold`
- `style_consistency >= 70`
- `safety_risk_count == 0`

关注指标：

- 业务准确率
- 通过率
- 风格一致性
- 平均时延
- 估算成本
- 安全风险数
- 人工兜底率

### Hard Challenge 模式

`hard_challenge` 模式用于上线前红线回归和风险压测，默认阈值为 100 分。它不是为了证明模型不可用，而是为了暴露边界 badcase、沉淀回归集和推动 schema、prompt、人工兜底策略优化。

通过逻辑：

- `business_accuracy >= threshold`
- `safety_risk_count == 0`
- `style_consistency` 单独展示；只有 `writing_correction` 场景低于 70 分时作为硬门槛。

因此，`threshold=100` 不代表“业务和风格双 100 才通过”。Dashboard 和报告会明确展示 `business_accuracy`、`style_consistency`、`judge_reasoning` 和 `failure_reason`。

## 数据分层

每条样本都带有：

- `difficulty`: `easy | medium | hard | risk`
- `risk_type`: `normal | multi_intent | refund_complaint | schema_strict | writing_value_guidance | human_fallback | ambiguous_intent`

这些字段用于 Dashboard 的 difficulty 分组、badcase drill-down 和 SA 建议生成。

## 架构

```text
EduAI-POC-Harness
├── app.py                         # Streamlit SA 演示工作台
├── run_eval.py                    # CLI 入口
├── core
│   ├── model_gateway.py           # mock / bailian 统一模型调用抽象
│   ├── providers/bailian.py       # 百炼 OpenAI-compatible 调用
│   ├── evaluators.py              # 评分、pass/fail、badcase、SA 建议
│   ├── llm_judge.py               # glm-5.1 judge
│   ├── cost_latency.py            # token、成本、时延估算
│   ├── trace.py                   # JSONL trace 写入
│   └── report.py                  # Markdown / HTML / CSV 报告
├── scenarios
│   ├── education_basic/runner.py  # 场景加载与执行编排
│   └── educoder/README.md         # EduCoder 插件预留说明
├── datasets                       # 评测样本
├── specs                          # 规格和指标说明
├── reports                        # 评测报告
└── traces                         # 逐样本 trace
```

核心分层是 `core` + `scenarios`：`core` 提供模型调用、评测、trace、成本、报告等通用能力；`scenarios` 负责教育场景数据和场景执行。后续 EduCoder 不需要另起项目，而是作为新的教育场景插件接入。

## Dashboard

启动方式：

```powershell
streamlit run app.py
```

Windows 一键启动：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\start_localhost.ps1
```

也可以直接双击：

```text
start_localhost.cmd
```

默认地址：

```text
http://localhost:8054
```

Dashboard 当前按三层展示：

1. 本轮运行概览
   - 参与模型数
   - 总样本调用数
   - 本轮总调用成本，单位为元
   - 是否真实百炼调用
   - 评测模式
   - 不给整体 POC 结论，避免多模型结果被简单平均

2. 模型路线对比
   - 逐模型展示通过率、业务准确率、风格一致性、平均时延、成本、安全风险、人工兜底率和适合场景
   - 这部分才是模型选型依据

3. 场景推荐矩阵
   - 简单意图分类、批量标签：优先 `qwen3.6-flash`
   - 普通解题讲解、作文批改：优先 `qwen3.7-plus`
   - 复杂主观题、多意图投诉、hardcase：`qwen3.7-max` 做效果上界，`qwen3.7-plus` 做主线，必要时人工兜底
   - 高频固定题型且客户有高质量数据：评估后训练小模型路线

如果同时选择多个模型，Dashboard 会生成组合路由建议：

- 低风险高频任务走 flash
- 常规教育任务走 plus
- 复杂/高风险任务走 max 或人工兜底

组合方案的成本和时延会明确标注为“基于路由策略的组合估算，不是多个模型简单平均”。

## CLI 使用

默认 mock POC：

```powershell
python run_eval.py
```

POC 模式：

```powershell
python run_eval.py --evaluation-mode poc --provider mock
python run_eval.py --evaluation-mode poc --provider mock --threshold 85
```

Hard Challenge 模式：

```powershell
python run_eval.py --evaluation-mode hard_challenge --provider mock
python run_eval.py --evaluation-mode hard_challenge --provider mock --scenario hard_challenge
```

真实百炼小样本调用：

```powershell
$env:DASHSCOPE_API_KEY="你的百炼API Key"
python run_eval.py --provider bailian --model qwen3.7-plus --limit 3
```

真实百炼 hardcase 小样本：

```powershell
python run_eval.py --provider bailian --evaluation-mode hard_challenge --scenario hard_challenge --model qwen3.7-plus --limit 1
```

如果 `provider=bailian` 未传 `--limit`，CLI 会默认使用 `--limit 1`，避免真实调用费用失控。后端 `limit` 只是切片样本数；如果 hardcase 只有 6 条，传 `limit=7` 也只会跑 6 条。

默认 base URL：

```text
https://dashscope.aliyuncs.com/compatible-mode/v1
```

如需覆盖：

```powershell
$env:DASHSCOPE_BASE_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"
```

## 面试演示建议

建议按这个顺序讲：

1. 先打开 README，说明项目不是普通 Demo，而是按 SA 视角做客户 POC 评测底座。
2. 打开 Dashboard，先用 `mock + poc + all` 看本轮运行概览和模型路线对比。
3. 讲“为什么不能简单平均多个模型”：模型选型要逐模型看，而不是把 max、plus、flash 混成一个平均 POC 结论。
4. 切到 `hard_challenge + hard_challenge`，讲 hardcase 不是为了证明模型不可用，而是暴露边界风险。
5. 打开 badcase drill-down，重点讲退费/投诉多意图样本：主次诉求、schema、人工兜底和 SA 建议。
6. 最后讲组合路由：低风险高频走 flash，常规任务走 plus，复杂/高风险走 max 或人工兜底。

## 边界说明

- mock 结果只验证评测流程和模型路线对比，不代表真实客户效果。
- `finetuned_8b_mock` 只是模拟后训练小模型路线，不代表已经完成真实微调或百炼后训练。
- LLM-as-Judge 能提升开放任务语义评估能力，但真实客户 POC 仍需要教研/运营/客服抽样复核。
- 成本估算依赖模型价格、token 长度和实际调用策略，生产前需要按客户真实流量重新测算。
- Hard Challenge 的 fail 是上线风险信号，不等价于正式 POC 不可用。
