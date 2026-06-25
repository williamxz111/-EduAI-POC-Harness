# 5 分钟面试共享屏幕演示脚本

## 0:00 - 0:30 项目定位

打开文件：`README.md`

演示说法：

“这个项目叫 EduAI-POC-Harness。它不是一个普通教育 AI Demo，而是一个面向在线教育客户的大模型 POC 评测工作台。客户真正要判断的不是某一次回答漂不漂亮，而是不同模型路线在效果、成本、时延、安全、人工兜底和 badcase 上，是否值得进入下一阶段 POC 或真实试点。”

业务价值：

- 先把项目定位讲清楚：服务教育客户 POC 决策。
- 强调 SA 视角：模型选型、风险解释和客户沟通都要能落到指标。

自然引出：

“教育场景高频、刚需、对成本和延迟敏感，所以这里同时比较通用大模型、低成本路线，以及后训练小模型路线的可能性。”

## 0:30 - 1:20 展示可运行能力

打开文件：`specs/spec.md`

重点展示位置：

- 已实现范围
- 模型调用设计
- 评测模式
- Dashboard 规格

演示说法：

“当前已经不是纯规划稿。它有 `mock` provider 跑确定性闭环，也有 `bailian` provider 做真实百炼/Qwen 小样本调用；真实调用时会优先用 `glm-5.1` 做 LLM-as-Judge，judge 失败再回退规则 evaluator。场景包括数学讲解、作文批改、教育 VOC 意图分类和 hard challenge 风险压测。”

业务价值：

- 展示项目已经跑通从样本、模型调用、评测、trace、report 到 Dashboard 的闭环。
- 说明真实调用默认用小样本 `limit` 控制成本。

自然引出：

“所以后面演示不是看单条回答，而是看模型路线对比和 badcase 定位。”

## 1:20 - 2:10 运行或说明评测命令

推荐 mock 演示命令：

```powershell
python run_eval.py --evaluation-mode poc --provider mock
python run_eval.py --evaluation-mode hard_challenge --provider mock --scenario hard_challenge
```

真实百炼小样本命令：

```powershell
$env:DASHSCOPE_API_KEY="你的百炼API Key"
python run_eval.py --provider bailian --evaluation-mode hard_challenge --scenario hard_challenge --model qwen3.7-plus --limit 1
```

演示说法：

“mock 模式用于稳定演示流程和模型路线差异；百炼模式用于真实模型小样本验证。CLI 在 `provider=bailian` 未传 `--limit` 时会默认限制为 1 条，避免演示时产生不可控成本。”

业务价值：

- 展示工程上有成本保护。
- 说明 mock 和真实 provider 的职责不同，避免误把 mock 当真实效果。

## 2:10 - 3:10 展示 Dashboard

启动方式：

```powershell
streamlit run app.py
```

或：

```powershell
.\start_localhost.ps1
```

重点展示：

- 本轮运行概览
- 模型路线对比
- 场景推荐矩阵
- 组合路由建议
- Difficulty 分组表现
- Badcase drill-down

演示说法：

“Dashboard 不把多个模型简单平均成一个整体 POC 结论。模型选型要看逐模型表现：flash 适合低风险高频任务，plus 做主线均衡路线，max 用来建立复杂任务效果上界。组合方案的成本和时延也标注为基于路由策略的估算，而不是多个模型的平均数。”

业务价值：

- 把技术指标翻译成模型路线建议。
- 避免客户被一个平均分误导。

## 3:10 - 4:00 展示指标体系

打开文件：`specs/poc_metrics.md`

重点展示位置：

- 业务准确率
- 风格一致性
- 平均时延
- 估算成本
- 安全风险数
- 人工兜底率
- Hard Challenge 模式规则

演示说法：

“POC 模式默认阈值是 90，适合客户初筛；Hard Challenge 默认阈值是 100，用来暴露上线前风险。Hard Challenge 的 fail 不等于模型不可用，而是告诉我们哪些样本要进入回归集，哪些场景要加 schema、prompt 或人工兜底。”

业务价值：

- 说明指标不是为了制造单一总分，而是帮助客户做下一步决策。
- 体现教育场景对安全、风格和人工接管的要求。

## 4:00 - 4:40 展示 badcase drill-down

打开 Dashboard 的 badcase 区域，或查看：

```text
reports/latest_report.md
reports/latest_trace_export.csv
traces/latest_trace.jsonl
```

演示说法：

“每条失败样本都会保留输入、模型输出、expected、rubric、业务准确率、风格一致性、judge reasoning、失败原因和 SA 建议。这样 badcase 不只是截图，而是能沉淀成下一轮 prompt、schema、模型路线或后训练优化的回归数据。”

业务价值：

- 展示可解释评测和持续迭代闭环。
- 让客户看到失败样本如何转化成行动建议。

## 4:40 - 5:00 说明 EduCoder 扩展边界

打开文件：`scenarios/educoder/README.md`

演示说法：

“EduCoder 当前只是预留插件，不声称已经实现代码执行或沙箱评测。它后续可以作为新的教育场景复用同一套 harness：学生提交代码、测试结果和运行错误作为输入，输出 code review、分层 hint、教师侧总结和人工兜底判断。”

业务价值：

- 展示架构可扩展，但不夸大当前成熟度。
- 把教育行业 POC 和 AI Coding 实训助教方向自然连接起来。

收尾说法：

“所以这个项目展示的是一个可运行、可解释、可回归的教育 AI POC 工程框架，而不是孤立的一次模型回答。”
