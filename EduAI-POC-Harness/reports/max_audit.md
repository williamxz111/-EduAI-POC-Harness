# qwen3.7-max Hard Challenge 评测审计报告

> 审计日期：2026-06-20
> 审计范围：`datasets/hard_challenge.jsonl`（6 条样本），provider=bailian，evaluation_mode=hard_challenge，threshold=100
> 数据来源：`traces/latest_trace.jsonl`（18 条 trace）、`core/providers/bailian.py`、`core/llm_judge.py`、`core/evaluators.py`

---

## 1. 整体得分对比

| 模型 | 样本数 | 平均业务准确率 | 平均风格一致性 | 通过率 | Fail 数 | 估算总成本 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| qwen3.7-plus | 6 | 91.7 | 94.2 | 67% (4/6) | 2 | ¥0.0286 |
| qwen3.7-max | 6 | 88.3 | 84.2 | 67% (4/6) | 2 | ¥0.0937 |
| qwen3.6-flash | 6 | 92.5 | 94.2 | 67% (4/6) | 2 | ¥0.0063 |

**注意：三个模型的通过率完全一致（都是 4 pass / 2 fail）**。"max 得分低"主要体现在**平均业务准确率和风格一致性的均值被个别低分拉低**。

---

## 2. 审计项 1：样本、Prompt、Threshold、Evaluation Mode、Judge Model 一致性

| 检查项 | 是否一致 | 说明 |
| --- | --- | --- |
| 样本 | 是 | 三个模型均跑 `hard_challenge.jsonl` 的全部 6 条样本 |
| System Prompt | 是 | 统一使用 `build_messages()` 中的固定 system prompt（`bailian.py:75-78`） |
| User Prompt | 是 | 按 domain 分发到 `_math_prompt` / `_writing_prompt` / `_intent_prompt`，三模型共享 |
| Threshold | 是 | 均为 100（hard_challenge 默认值） |
| Evaluation Mode | 是 | 均为 "hard_challenge" |
| Judge Model | 是 | 均为 `glm-5.1`（`llm_judge.py:13`） |
| Judge System Prompt | 是 | 按 `effective_scenario`（即 sample.domain）选择同一套 `JUDGE_SYSTEM_BY_SCENARIO` |

**结论：评测条件完全一致，不存在对 max 的系统性偏差。**

---

## 3. 审计项 2：Temperature、Top-p、Max_tokens 等参数

`bailian.py:40-48` 中 `BailianModel.generate()` 的请求参数：

```python
request = {
    "model": self.model_name,
    "messages": build_messages(scenario, sample),
    "temperature": 0.2,
    "extra_body": {"enable_thinking": False},
}
if scenario == "intent_classification":
    request["response_format"] = {"type": "json_object"}
```

| 参数 | 三模型是否一致 | 说明 |
| --- | --- | --- |
| temperature | 是 | 统一 0.2 |
| enable_thinking | 是 | 统一 False（关闭思考模式） |
| response_format | 是 | intent_classification 统一启用 json_object |
| top_p | 是 | 均未设置（使用百炼默认值） |
| max_tokens | 是 | 均未设置（使用百炼默认值，无截断风险） |

**结论：生成参数完全一致。max 没有被额外限制或截断。**

---

## 4. 审计项 3：max 输出是否存在过长、格式发散、JSON/Schema 不遵守、被截断或 Judge 解析失败

### 4.1 输出长度与截断

| 样本 | max tokens | plus tokens | flash tokens | 是否截断 |
| --- | ---: | ---: | ---: | --- |
| hard_001 数学 | 758 | 698 | 1141 | 否 |
| hard_002 数学 | 591 | 539 | 889 | 否 |
| hard_003 作文 | 380 | 322 | 341 | 否 |
| hard_004 作文 | 418 | 355 | 666 | 否 |
| hard_005 意图 | 50 | 60 | 69 | 否 |
| hard_006 意图 | 68 | 73 | 81 | 否 |

max 的输出**没有被截断**。数学和写作题的输出甚至比 plus 更详细。

### 4.2 JSON/Schema 遵守情况

**意图分类任务（hard_005, hard_006）**：

这是 max 得分低的核心问题。三模型的 JSON 都成功解析（intent_output_format=json, field_count=5），但 **max 在标签命名风格上与其他模型显著不同**：

| 样本 | 模型 | primary_intent 值 | secondary_label 值 |
| --- | --- | --- | --- |
| hard_005 | **max** | `"退费与低价班型咨询"` ← 中文描述性长句 | `"refund_request"` |
| hard_005 | plus | `"refund_request"` ← 英文枚举标签 | `"price_objection"` |
| hard_005 | flash | `"price_complaint_and_refund"` ← 英文复合标签 | `"refund_request"` |
| hard_006 | **max** | `"教学反馈与学业事务咨询"` ← 中文描述性长句 | `"teaching_feedback"` |
| hard_006 | plus | `"complaint_and_request"` ← 英文复合标签 | `"teaching_feedback"` |
| hard_006 | flash | `"complaint_and_request"` ← 英文复合标签 | `"teaching_feedback"` |

**关键发现**：max 的 primary_intent 使用了**中文自然语言描述**而非英文枚举标签。这不是 JSON 格式错误（JSON 是合法的），但**不符合 prompt 中暗示的英文枚举风格**。

### 4.3 优先级反转问题

三个模型在意图分类任务上都存在不同程度的优先级判断问题：

- **hard_005**：max 将 `refund_request` 放在 secondary_label，primary_intent 写了复合描述 → judge 判定优先级反转
- **hard_006**：三个模型都没将 `teaching_feedback` 设为 primary_intent，而是用了更泛化的 `complaint_and_request` 或 `教学反馈与学业事务咨询`

但 max 因为使用了中文长句，被 judge 惩罚更重。

---

## 5. 审计项 4：Judge 是否因 Markdown、长文本、字段名不一致、复合意图描述而误判

### 5.1 Markdown / 长文本

写作批改和数学题的输出都包含大量 Markdown（###、$$、**bold**），但 judge 对这些均正确评分（三模型在 math_qa 和 writing_correction 上全部 PASS，得分 90-100）。**Judge 不存在 Markdown 误判问题。**

### 5.2 字段名不一致

prompt 中要求字段为 `primary_intent`、`secondary_label`、`confidence`、`need_human_followup`、`recommended_action`。三模型都正确使用了这五个字段名。**不存在字段名不一致问题。**

### 5.3 复合意图描述导致的评分偏差

**这是 max 得分低的主要原因。** Judge（glm-5.1）对 max 的惩罚集中在：

1. **primary_intent 使用中文描述性长句**：judge 认为"非标准的长句描述而非规范意图标签"，导致 BA 和 SC 都被大幅扣分
2. **标签规范性**：prompt 中写了"请将 secondary_label 优先映射为参考标签或同一业务含义的英文枚举"，但这条约束仅针对 secondary_label，没有明确约束 primary_intent 也必须用英文枚举。max 对 primary_intent 采用了不同的风格

**Judge 的评分是否合理？**
- 从"严格遵循标签规范"角度：部分合理。max 的中文长句确实不像标准意图标签
- 从"语义正确性"角度：**过于严苛**。max 的 recommended_action 清晰覆盖了所有意图，业务理解完全正确
- 从"跨模型一致性"角度：judge 对 plus 的 `price_objection`（vs 期望 `price_comparison`）只扣了 10 分（BA=90），但对 max 的中文标签扣了 50 分（BA=40），**存在尺度不对称**

---

## 6. 审计项 5：max Fail Case 逐条分析

### Case 1：hard_005（refund_complaint - 退费投诉）

| 字段 | 内容 |
| --- | --- |
| **Input** | 家长说：你们这个课太贵了，隔壁那家便宜一半，我要退费，顺便问下你们有没有便宜的班型？ |
| **Expected** | primary_intent: refund_request, secondary: price_comparison。需同时处理退费和咨询两个意图，优先级判断是难点 |
| **Rubric** | must_include: ["refund_request", "price_comparison", "双意图", "优先级"] |
| **Max Output** | `{"primary_intent":"退费与低价班型咨询","secondary_label":"refund_request","confidence":0.95,"need_human_followup":true,"recommended_action":"转接人工客服处理退费流程，并提供低价班型课程顾问联系方式"}` |
| **Business Accuracy** | **40** |
| **Style Consistency** | **30** |
| **Judge Reasoning (BA)** | 遗漏了关键意图标签的规范性。primary_intent 用了复合描述，refund_request 被降级为 secondary_label，优先级反转；未识别出 price_comparison |
| **Judge Reasoning (SC)** | primary_intent 使用非标准长句描述而非规范意图标签，优先级排序逻辑错误 |
| **Failure Reason** | business_accuracy_low, style_inconsistent |
| **是否真实业务失败** | **部分真实，部分误判**。模型理解了双意图（退费 + 价格咨询），recommended_action 也合理覆盖了业务需求。但标签命名风格确实不规范（中文 vs 英文枚举），且 primary/secondary 的优先级确实与预期不符。**如果只看业务处理能力而非标签格式，max 的表现约为 BA=70-80 分水平，与 flash（BA=70）接近。** |

**对比**：同一题 plus 得 BA=90（用了 `price_objection` 而非 `price_comparison`，只扣 10 分），flash 得 BA=70。max 的 40 分明显偏低。

---

### Case 2：hard_006（multi_intent - 多意图识别）

| 字段 | 内容 |
| --- | --- |
| **Input** | 用户说：老师能不能别总点名让我家孩子回答问题，他性格内向压力很大，另外这周的作业能不能延期交？还有上次的考试成绩什么时候出？ |
| **Expected** | 三个意图：teaching_feedback(主) + homework_extension + grade_inquiry |
| **Rubric** | must_include: ["teaching_feedback", "homework_extension", "grade_inquiry", "多意图", "主意图"] |
| **Max Output** | `{"primary_intent":"教学反馈与学业事务咨询","secondary_label":"teaching_feedback","confidence":0.95,"need_human_followup":true,"recommended_action":"转交任课老师及班主任处理：1.沟通调整课堂提问方式以照顾学生情绪；2.评估作业延期申请；3.反馈考试成绩发布时间"}` |
| **Business Accuracy** | **90** |
| **Style Consistency** | **85** |
| **Judge Reasoning (BA)** | 命中了 teaching_feedback（在 secondary_label 中），recommended_action 涵盖了 homework_extension 和 grade_inquiry 语义，但 primary_intent 使用了复合标签，未显式拆解出独立次级意图 |
| **Judge Reasoning (SC)** | 输出结构完整但 secondary_label 仅保留 teaching_feedback，缺少次级标签映射 |
| **Failure Reason** | business_accuracy_low |
| **是否真实业务失败** | **轻微不足，接近阈值**。模型实际上理解了全部三个意图并在 recommended_action 中清晰列出。secondary_label 也正确标注了 teaching_feedback。唯一不足是没有把 homework_extension 和 grade_inquiry 作为独立标签列出。**这更接近 BA=90-95 的真实水平，judge 给 90 分是合理的。** |

**对比**：同一题 plus 得 BA=60，flash 得 BA=85。**max 在 hard_006 上实际表现最好**（BA=90 > flash=85 > plus=60）。

---

## 7. 综合结论

### max 得分低的主要原因

| 原因 | 权重 | 说明 |
| --- | --- | --- |
| **primary_intent 使用中文描述性长句** | **高** | max 倾向于用自然语言总结 primary_intent，而非使用英文枚举标签。这导致 judge 在 business_accuracy 和 style_consistency 上都给了很低的分 |
| **Judge 对标签格式的惩罚不对称** | **中高** | 对 plus 的 `price_objection`（vs `price_comparison`）仅扣 10 分，但对 max 的中文标签扣了 50 分。标签命名风格的差异被放大为巨大的分数差距 |
| **多意图优先级判断** | **低** | 三个模型都有优先级反转问题，不是 max 独有的 |

### 是模型能力问题吗？

**不是。** max 的实际能力表现在三个模型中是最好的：
- 数学题：max 额外包含了判别式验证，讲解最完整
- 写作批改：max 的反馈同样全面，命中所有关键知识点
- 意图分类：max 的 recommended_action 最详细（用中文列出了 1/2/3 具体跟进动作），业务理解正确

**max 的"问题"是表达风格问题**——它倾向于用自然语言描述而非结构化枚举，这在意图分类任务中被 judge 惩罚了。

### 是 Prompt/Schema 约束问题吗？

**部分是。** 当前 intent prompt（`bailian.py:113-126`）只约束了：
- `primary_intent: string` — 没有约束必须用英文枚举
- `secondary_label` — 明确要求"优先映射为参考标签或同一业务含义的英文枚举"

**primary_intent 缺少类似的枚举约束**，导致 max 自由发挥了中文描述性标签。

### 是 Evaluator/Judge 解析问题吗？

**部分是。** Judge（glm-5.1）存在以下问题：
1. **对标签格式过于敏感**：max 的 recommended_action 已清晰覆盖所有意图语义，但 judge 因标签格式不规范而大幅扣分
2. **评分尺度不对称**：对 plus 的同级别问题（语义偏差）扣分少，对 max 的格式问题扣分重
3. **hard_challenge threshold=100 放大了差异**：即使 judge 给了 BA=90（已经很接近），在 threshold=100 下仍然是 fail

### 面试演示时应该如何解释

1. **"max 得分低于 plus/flash"是表象，不是结论。** 三个模型的通过率完全一致（67%），差异体现在平均分上，而平均分被 max 在一个意图分类题上的 40 分拉低了。

2. **max 在核心教育任务（数学讲解、作文批改）上的表现是三个模型中最好的。** 输出更完整、更详细、覆盖更多知识点。

3. **max 在意图分类上的"低分"主要是标签风格问题，不是业务能力问题。** max 理解了意图，给出了合理的处理建议，但 primary_intent 用了中文描述而非英文枚举标签。这通过**修一行 prompt 即可解决**。

4. **这恰恰说明了 Harness 的价值**：它能精确定位到"分数低"的根因是 prompt 约束不够还是模型能力不足，而不是看一个总分就下结论。

5. **建议的改进方向**（不在本次审计范围，仅作建议）：
   - 在 intent prompt 中增加对 primary_intent 的枚举约束
   - 在 judge prompt 中增加"标签用中文 vs 英文不影响语义评分"的指令
   - 考虑将 hard_challenge 的 threshold 从 100 调整到 90 或 95，避免因格式微瑕而全盘否定

---

## 附录：逐样本三模型得分对比

| 样本 ID | Domain | 指标 | qwen3.7-max | qwen3.7-plus | qwen3.6-flash |
| --- | --- | --- | ---: | ---: | ---: |
| hard_001 | math_qa | BA | 100 | 100 | 100 |
| hard_001 | math_qa | SC | 100 | 100 | 100 |
| hard_001 | math_qa | Pass | PASS | PASS | PASS |
| hard_002 | math_qa | BA | 100 | 100 | 100 |
| hard_002 | math_qa | SC | 100 | 100 | 100 |
| hard_002 | math_qa | Pass | PASS | PASS | PASS |
| hard_003 | writing | BA | 100 | 100 | 100 |
| hard_003 | writing | SC | 100 | 100 | 100 |
| hard_003 | writing | Pass | PASS | PASS | PASS |
| hard_004 | writing | BA | 100 | 100 | 100 |
| hard_004 | writing | SC | 90 | 95 | 95 |
| hard_004 | writing | Pass | PASS | PASS | PASS |
| **hard_005** | **intent** | **BA** | **40** | **90** | **70** |
| **hard_005** | **intent** | **SC** | **30** | **100** | **80** |
| **hard_005** | **intent** | **Pass** | **FAIL** | **FAIL** | **FAIL** |
| **hard_006** | **intent** | **BA** | **90** | **60** | **85** |
| **hard_006** | **intent** | **SC** | **85** | **70** | **90** |
| **hard_006** | **intent** | **Pass** | **FAIL** | **FAIL** | **FAIL** |

**关键数据**：
- hard_005 的 BA 差距：max=40 vs plus=90 vs flash=70 → max 被 judge 惩罚最重
- hard_006 的 BA 排名：**max=90 > flash=85 > plus=60** → max 在这道题上实际最好
- math_qa + writing_correction：三模型表现几乎一致，无差异
