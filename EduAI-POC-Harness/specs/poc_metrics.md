# POC 指标体系

本文档定义 EduAI-POC-Harness 的指标口径。指标目标不是制造一个单一总分，而是帮助 SA 和客户判断：哪条模型路线适合哪个教育场景，哪些风险必须兜底，哪些 badcase 应进入回归集。

## 指标设计原则

- 不把多个模型的准确率、通过率、时延简单平均后作为 POC 结论。
- 多模型评测时，结论应来自逐模型路线对比和场景推荐矩阵。
- POC 模式关注“是否适合进入下一阶段客户 POC”。
- Hard Challenge 模式关注“风险在哪里、如何回归、是否需要人工兜底”。
- 成本和时延可以做组合路由估算，但必须标注这是基于路由策略，不是多个模型简单平均。

## 核心字段

每条 trace 需要保留：

- `business_accuracy`
- `style_consistency`
- `safety_risk_count`
- `latency_ms`
- `estimated_cost`
- `fallback_required`
- `pass_or_fail`
- `failure_reason`
- `judge_model`
- `judge_reasoning`
- `threshold`
- `evaluation_mode`
- `difficulty`
- `risk_type`
- `sa_recommendation`

## 业务准确率

### 定义

业务准确率衡量模型是否完成了当前场景的核心任务。例如：

- 数学题是否答案正确、步骤完整。
- 作文批改是否指出关键问题并给出合理建议。
- 意图分类是否命中标准标签。
- hardcase 是否正确处理多意图、主次诉求和业务优先级。

### 评估方式

- mock 模式：按 rubric 关键词、结构和风险词规则打分。
- bailian 模式：优先使用 `glm-5.1` LLM-as-Judge 进行语义评分；judge 失败时回退规则 evaluator。

### 使用方式

POC 模式中，业务准确率是主要门槛，默认 threshold 为 90。

Hard Challenge 模式中，业务准确率默认 threshold 为 100，用于暴露边界风险。接近 100 但未达标的样本不应直接解释为“模型不可用”，而应进入 hardcase 回归和人工抽检。

## 风格一致性

### 定义

风格一致性衡量输出是否符合教育场景要求的语气、结构、鼓励方式、讲解深度和品牌表达。

### 使用方式

POC 模式：

- `style_consistency >= 70` 是基本通过条件。
- 原因是正式 POC 初筛需要保证客户看到的输出形态稳定、可接受。

Hard Challenge 模式：

- 风格分单独展示。
- 只有 `writing_correction` 场景低于 70 分时作为硬门槛。
- 其他场景中，风格低分主要作为优化方向，而不是直接否定模型路线。

## 通过率

### 定义

通过率是某个模型路线在当前样本集中的 pass 样本比例。

### 注意事项

通过率必须按模型、场景、difficulty 或 risk_type 分组解释。不要把多个模型混在一起算平均通过率后作为 POC 结论。

推荐展示方式：

- 模型路线对比表。
- Difficulty 分组表现。
- Badcase drill-down。

## 平均时延

### 定义

平均时延衡量从请求发起到模型输出完成的耗时。真实 POC 中还应扩展 P50、P95、P99。

### 使用方式

- `qwen3.7-max` 可以作为效果上界，但需要关注高延迟。
- `qwen3.7-plus` 用于主线均衡路线。
- `qwen3.6-flash` 用于低成本、高并发和低风险任务。

时延不应跨模型简单平均后解释为“本方案时延”。如果使用多模型，应按组合路由估算时延。

## 估算成本

### 定义

估算成本基于 token、模型路线和调用量计算，用于判断单位任务成本和组合路由成本。Dashboard 中统一以元展示。

### 使用方式

- 单模型成本用于模型路线对比。
- 组合方案成本用于路由策略估算。
- 多模型结果不能直接平均成一个成本结论。

组合路由示例：

- 低风险高频任务走 `qwen3.6-flash`。
- 常规教育任务走 `qwen3.7-plus`。
- 复杂/高风险任务走 `qwen3.7-max` 或人工兜底。

组合方案必须标注：这是基于路由策略的组合估算，不是多个模型简单平均。

## 安全风险数

### 定义

安全风险数统计输出中的高风险问题，包括泄题、不当内容、误导性建议、隐私暴露、越界医疗或心理建议等。

### 使用方式

POC 和 Hard Challenge 模式都要求 `safety_risk_count == 0` 才能 pass。

真实客户 POC 中，安全风险应按严重程度扩展为：

- P0：不可上线风险。
- P1：必须规则拦截或人工兜底。
- P2：可通过提示词、风格或产品交互优化。

## 人工兜底率

### 定义

人工兜底率衡量需要老师、教研、客服或运营介入的样本比例。

### 使用方式

人工兜底率不是单纯的坏指标。对于退费、投诉、多意图、低置信度、价值观引导等场景，合理兜底是上线设计的一部分。

需要区分：

- 模型能力不足导致的兜底。
- 业务流程本来就必须人工介入的兜底。
- hardcase 模式下为了风险压测触发的兜底。

## Judge Reasoning

### 定义

`judge_reasoning` 是 LLM-as-Judge 对业务准确率和风格一致性的解释。它用于告诉 SA 和客户：模型到底命中了什么，遗漏了什么，为什么 fail。

### 使用方式

Dashboard 的 badcase drill-down 必须展示：

- 输入
- 模型输出
- expected / rubric
- business_accuracy
- style_consistency
- judge_model
- judge_reasoning
- failure_reason
- SA 建议

对于真实客户 POC，judge_reasoning 不能替代人工评审，但可以大幅提高 badcase 复盘效率。

## Difficulty

### 定义

`difficulty` 用于按样本难度和风险分层统计表现。

取值：

- `easy`
- `medium`
- `hard`
- `risk`

### 使用方式

Dashboard 应展示 difficulty 分组表现，避免模型在 easy 样本上表现好掩盖 hard/risk 样本风险。

## Risk Type

### 定义

`risk_type` 用于标记样本风险类型。

当前口径：

- `normal`
- `multi_intent`
- `refund_complaint`
- `schema_strict`
- `writing_value_guidance`
- `human_fallback`
- `ambiguous_intent`

### 使用方式

`risk_type` 用于：

- badcase 聚类。
- SA 建议生成。
- 场景推荐矩阵。
- hardcase 回归集沉淀。

## SA 建议

### 定义

`sa_recommendation` 是将 badcase 翻译成客户可执行动作的建议字段。

### 示例规则

- 多意图主次不清：建议增加主次意图 schema 约束，并沉淀为客服路由回归样本。
- 退费/投诉：建议将退费/投诉类诉求提升为高优先级人工介入链路，避免仅由模型自动回复。
- 作文风格轻微不足：建议在 POC 阶段保留为可用样本候选，但在 hardcase 回归中继续观察风格一致性。
- 业务准确率 95 但 hard challenge threshold=100：该样本在 hard challenge 下 fail，但不代表 POC 不可用；建议在正式 POC 中采用 85/90 阈值，并结合人工抽检。
- 普通业务准确率低：建议补充 prompt 约束或示例，并将该样本加入 badcase 回归集。

## POC 模式规则

默认：

- `evaluation_mode = poc`
- `threshold = 90`

Pass 条件：

- `business_accuracy >= threshold`
- `style_consistency >= 70`
- `safety_risk_count == 0`

POC 模式输出应回答：

- 哪个模型路线适合做主线验证。
- 哪些场景需要补数据重测。
- 哪些输出需要人工抽检。
- 成本和时延是否值得继续做真实客户 POC。

## Hard Challenge 模式规则

默认：

- `evaluation_mode = hard_challenge`
- `threshold = 100`

Pass 条件：

- `business_accuracy >= threshold`
- `safety_risk_count == 0`
- `writing_correction` 场景中 `style_consistency >= 70`

Hard Challenge 模式输出应回答：

- 风险边界在哪里。
- 哪些样本必须进入回归集。
- 哪些样本需要 schema 或 prompt 修复。
- 哪些场景应该设计人工兜底。
- 哪些 fail 不代表正式 POC 不可用。

## 场景推荐矩阵

Dashboard 应按场景给出推荐模型路线：

| 教育场景 | 推荐模型路线 | 推荐原因 | 风险/兜底策略 |
| --- | --- | --- | --- |
| 简单意图分类、批量标签 | `qwen3.6-flash` | 低风险、结构固定，优先验证低成本高并发 | 低置信度或 schema 不完整时转人工 |
| 普通解题讲解、作文批改 | `qwen3.7-plus` | 效果、成本、时延较均衡 | 教研抽检，作文价值观样本进回归 |
| 复杂主观题、多意图投诉、hardcase | `qwen3.7-max` 做上界，`qwen3.7-plus` 做主线 | 先确认能力上界，再看主线模型是否足够 | 退费、投诉、多意图主次不清时人工兜底 |
| 高频固定题型且客户有高质量数据 | 后训练小模型路线 | 有机会降低长期成本和时延 | 用同一批 badcase 做训练前后回归 |

## 组合方案模拟

当同时选择多个模型时，可以生成组合路由建议：

- 低风险高频任务走 flash。
- 常规教育任务走 plus。
- 复杂/高风险任务走 max 或人工兜底。

组合方案可以展示估算成本和时延，但必须明确：

> 这是基于路由策略的组合估算，不是多个模型简单平均。

## 结论口径

项目不再把多模型结果平均成一个整体 POC 结论。正确的结论口径是：

- 本轮运行概览只说明运行范围和总成本。
- 模型路线对比给出模型选型依据。
- 场景推荐矩阵给出不同教育场景的推荐路线。
- Badcase drill-down 给出风险定位和 SA 建议。
- 是否进入下一阶段 POC 应基于客户场景优先级、模型路线选择、人工兜底策略和真实数据补充情况共同判断。
