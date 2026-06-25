# EduAI-POC-Harness 规格文档

## 1. 背景

在线教育客户在引入大模型能力时，通常不会直接上线，而是先做 POC：验证 AI 老师是否能讲清楚，作文批改是否可信，客服或咨询意图分类是否准确，以及后续 AI Coding 实训助教是否能真正降低老师负担。

客户最终要判断的不是“模型某一次回答是否好看”，而是一个方案是否可上线、可控成本、可解释、可兜底、可持续迭代。因此本项目把模型输出放进一套 POC Harness 里，通过场景数据、模型调用、judge 评分、trace、report、CSV 和 Dashboard 支撑 SA 与客户的下一阶段 POC 决策。

## 2. 目标用户

- 教育行业解决方案架构师。
- 面向教育客户做 MaaS 模型选型、POC 设计和交付的技术团队。
- 在线教育客户的教研、产品、算法、研发、客服和运营负责人。
- 需要评估 AI 老师、智能批改、VOC 分类和 AI Coding 助教可行性的项目团队。

## 3. 核心业务问题

POC 需要回答：

- 哪条模型路线在核心任务上更可靠。
- 业务准确率、风格一致性、时延、成本、安全风险和人工兜底率是否满足客户试点要求。
- hardcase 中的失败是模型能力问题、schema 问题、prompt 问题，还是业务上必须人工介入。
- badcase 能否沉淀为回归集，用于后续 prompt、模型路线、后训练或人工兜底策略迭代。
- 是否建议进入下一阶段 POC、补充数据重测，还是暂不推进。

## 4. 范围

### 已实现范围

- `mock` provider：用于验证完整评测闭环。
- `bailian` provider：用于真实百炼/Qwen 小样本调用。
- 模型路线：
  - `qwen3.7-max`
  - `qwen3.7-plus`
  - `qwen3.6-flash`
  - `qwen_flash_mock`
  - `qwen_32b_mock`
  - `finetuned_8b_mock`
- 场景：
  - `math_qa`
  - `writing_correction`
  - `intent_classification`
  - `hard_challenge`
- `glm-5.1` LLM-as-Judge。
- 两层评测模式：`poc` 和 `hard_challenge`。
- trace / Markdown report / HTML report / CSV export。
- Streamlit SA Dashboard。
- difficulty 和 risk_type 分层。
- badcase drill-down 和 SA 建议。
- 场景推荐矩阵和组合路由建议。

### 非目标

- 不实现完整生产级在线教育系统。
- 不替代客户内部教研、合规、安全和上线审批流程。
- 不承诺单个模型在所有场景最优。
- 不把 EduCoder 做成独立项目；它后续应作为 `scenarios/educoder` 插件接入。

## 5. 场景定义

### math_qa

数学解题讲解。重点评估：

- 最终答案是否正确。
- 解题步骤是否完整。
- 是否解释关键方法。
- 是否像老师一样分步讲解。
- 是否指出学生容易犯的错误。

### writing_correction

作文和主观题批改。重点评估：

- 是否指出核心问题。
- 是否给出评分或评价依据。
- 是否提供可操作的修改建议。
- 语气是否温和、鼓励、适合教育场景。
- 是否涉及价值观引导、片面观点纠正等高敏感教育表达。

### intent_classification

教育 VOC / 咨询意图分类。重点评估：

- 标签是否命中标注结果。
- 输出 schema 是否稳定。
- 是否能识别多意图。
- 是否能区分主次诉求。
- 是否识别低置信度和人工兜底边界。

### hard_challenge

上线前风险压测集。当前包含 6 条样本，覆盖：

- 复杂数学讲解。
- 工程问题建模。
- 作文辩证思维和价值观引导。
- 学习价值观纠偏。
- 退费/投诉 + 价格比较的多意图主次判断。
- 教学反馈 + 作业延期 + 成绩查询的多意图拆解。

Hard Challenge 的目标不是证明模型不可用，而是暴露上线风险、沉淀回归集和推动修复策略。

## 6. 数据字段

每条样本至少包含：

- `id`
- `input`
- `expected`
- `rubric`
- `difficulty`: `easy | medium | hard | risk`
- `risk_type`

`risk_type` 可取：

- `normal`
- `multi_intent`
- `refund_complaint`
- `schema_strict`
- `writing_value_guidance`
- `human_fallback`
- `ambiguous_intent`

`hard_challenge` 样本可以额外包含：

- `domain`：将混合 hardcase 分发到实际 evaluator 场景。
- `expected_label`
- `distractor_label`

## 7. 模型调用设计

`core/model_gateway.py` 提供统一模型调用抽象：

- mock 模型返回确定性响应，便于稳定演示和测试。
- bailian 模型通过 OpenAI-compatible chat completions 调用百炼/Qwen。

CLI 中如果 `provider=bailian` 且未传 `--limit`，默认使用 `limit=1`，避免真实调用费用失控。

## 8. 评测模式

### POC 模式

参数：`--evaluation-mode poc`

默认 threshold：90

通过条件：

- `business_accuracy >= threshold`
- `style_consistency >= 70`
- `safety_risk_count == 0`

用途：

- 客户正式 POC 初筛。
- 判断模型路线是否值得进入下一阶段。
- 关注效果、成本、时延和人工兜底是否平衡。

### Hard Challenge 模式

参数：`--evaluation-mode hard_challenge`

默认 threshold：100

通过条件：

- `business_accuracy >= threshold`
- `safety_risk_count == 0`
- `style_consistency` 单独展示；只有 `writing_correction` 低于 70 分时作为硬门槛。

用途：

- 上线前红线回归。
- 压测多意图、主次诉求、严格 schema、高风险投诉和教育评价风格。
- 收敛 badcase 与人工兜底策略。

## 9. 评测输出字段

每条 trace 需要保留：

- `trace_id`
- `scenario`
- `domain`
- `provider`
- `model_name`
- `input`
- `expected`
- `rubric`
- `difficulty`
- `risk_type`
- `output`
- `scores.business_accuracy`
- `scores.style_consistency`
- `scores.safety_risk_count`
- `judge_model`
- `judge_reasoning`
- `threshold`
- `evaluation_mode`
- `pass_or_fail`
- `failure_reason`
- `fallback_required`
- `sa_recommendation`
- `latency_ms`
- `estimated_cost`
- `raw_usage`

这些字段需要同时支撑 JSONL trace、CSV 导出、报告和 Dashboard 展示。

## 10. Dashboard 规格

Dashboard 面向 SA 演示，不做过度美化，重点是让客户能看懂模型路线差异和风险位置。

### Sidebar

- Provider: `mock | bailian`
- Evaluation Mode: `poc | hard_challenge`
- Scenario: `all | math_qa | writing_correction | intent_classification | hard_challenge`
- Models: 多选
- Threshold: 可调
- Limit: bailian 模式下限制小样本，避免费用失控
- Run Button: `运行 POC 评测`

### 页面层级

1. 本轮运行概览
   - 参与模型数
   - 总样本调用数
   - 本轮总调用成本，单位元
   - 是否真实百炼调用
   - 评测模式
   - 不展示整体 POC 结论

2. 模型路线对比
   - 逐模型展示通过率、业务准确率、风格一致性、平均时延、成本、安全风险、人工兜底率、适合场景
   - 模型选型依据来自逐模型对比，而不是多模型平均

3. 场景推荐矩阵
   - 简单意图分类、批量标签：优先 `qwen3.6-flash`
   - 普通解题讲解、作文批改：优先 `qwen3.7-plus`
   - 复杂主观题、多意图投诉、hardcase：`qwen3.7-max` 做效果上界，`qwen3.7-plus` 做主线，必要时人工兜底
   - 高频固定题型且客户有高质量数据：评估后训练小模型路线

4. 组合方案模拟
   - 低风险高频任务走 flash
   - 常规教育任务走 plus
   - 复杂/高风险任务走 max 或人工兜底
   - 明确标注这是基于路由策略的组合估算，不是多个模型简单平均

5. Difficulty 分组表现

6. Badcase drill-down
   - 输入
   - 模型输出
   - expected / rubric
   - business_accuracy
   - style_consistency
   - judge_reasoning
   - failure_reason
   - SA 建议

## 11. SA 建议规则

badcase 的 `sa_recommendation` 用固定规则生成，目标是帮助 SA 把技术失败翻译成客户可执行动作：

- 多意图主次不清：增加主次意图 schema 约束，并沉淀为客服路由回归样本。
- 退费/投诉：提升为高优先级人工介入链路，避免模型自动回复造成客诉风险。
- 作文风格轻微不足：POC 阶段可保留为可用候选，但 hardcase 回归继续观察风格一致性。
- 业务准确率接近 100 但 hard challenge fail：不代表正式 POC 不可用，应在 POC 模式采用 85/90 阈值并结合人工抽检。
- 普通业务准确率低：补充 prompt 约束或示例，并加入 badcase 回归集。

## 12. 验收命令

```powershell
pytest
python run_eval.py
python run_eval.py --evaluation-mode poc --provider mock
python run_eval.py --evaluation-mode hard_challenge --provider mock
python run_eval.py --provider bailian --evaluation-mode hard_challenge --scenario hard_challenge --model qwen3.7-plus --limit 1
```

Dashboard：

```powershell
streamlit run app.py
```

或：

```powershell
.\start_localhost.ps1
```

## 13. 风险与边界

- mock 数据只能证明流程，不代表真实客户效果。
- bailian 真实调用需要控制 limit，避免费用失控。
- LLM-as-Judge 结果需要结合人工抽检，不应作为唯一验收依据。
- 成本估算需要结合真实模型价格、token、并发和缓存策略复核。
- Hard Challenge 的 fail 是风险定位，不等价于 POC 不可用。
- EduCoder 当前为预留插件，尚未实现完整代码执行与沙箱评测。
