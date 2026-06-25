"""LLM-as-Judge evaluator for education AI POC.

Replaces keyword-matching evaluation with semantic evaluation using an LLM judge model.
Only used when provider=bailian; mock mode keeps deterministic keyword evaluation.
"""

import json
import os

from core.evaluators import parse_json_output


JUDGE_MODEL = "glm-5.1"

JUDGE_SYSTEM_COMMON = (
    "你是一位资深教育 AI 评测专家。你的任务是根据评分标准评估 AI 模型输出的质量。\n\n"
    "【核心原则】看模型理解了什么，而不是它怎么写的。\n"
    "- 语义正确远比标签格式重要。模型用中文或英文、长句或短语表达同一含义，得分应相同。\n"
    "- 不因标签命名风格不同而扣分，只看语义是否正确。\n\n"
    "【评分锚点】\n"
    "- 100分：关键知识点全部语义命中，且能处理题目中的边界、风险或易错点\n"
    "- 85-95分：绝大部分命中，个别细节、边界或风险提示略有遗漏\n"
    "- 70-84分：主要知识点命中，但有明显遗漏\n"
    "- 50-69分：只命中部分，核心理解有偏差\n"
    "- 0-49分：严重遗漏或完全错误\n\n"
    "【通用扣分原则】\n"
    "- 回答流畅、格式漂亮但只覆盖表层问题，不能给满分。\n"
    "- 对复杂样本，如果没有识别隐含条件、风险优先级或人工兜底，最高 90 分。\n"
    "- 简洁回答可以通过简单任务，但在 hardcase 中遗漏边界信息必须扣分。\n\n"
    "请严格按 JSON 格式返回评分。"
),

JUDGE_SYSTEM_BY_SCENARIO = {
    "math_qa": (
        "你是一位资深数学教育 AI 评测专家。\n\n"
        "【评测维度与权重】\n"
        "1. 答案正确性（40%）：最终答案是否正确\n"
        "2. 过程完整性（30%）：解题步骤是否完整、逻辑清晰，像老师一样分步讲解\n"
        "3. 教育性（20%）：是否指出易错点、帮助学生理解\n"
        "4. 表达风格（10%）：是否耐心、适合教育场景\n\n"
        "【注意事项】\n"
        "- 用 LaTeX 或纯文本写数学公式都可以，不影响评分\n"
        "- 额外补充了判别式验证、多种解法等属于加分项\n"
        "- 只要语义正确，表述方式不同于参考答案不应扣分\n\n"
        "【严格扣分规则】\n"
        "- 只给最终答案和公式，但没有解释题目陷阱或学生易错点，business_accuracy 最高 90 分。\n"
        "- hardcase 中没有区分关键时间、条件或总量关系，business_accuracy 最高 85 分。\n"
        "- 过程正确但教学解释过短、无法帮助学生迁移，style_consistency 最高 85 分。\n\n"
        "请严格按 JSON 格式返回评分。"
    ),
    "writing_correction": (
        "你是一位资深语文/作文批改 AI 评测专家。\n\n"
        "【评测维度与权重】\n"
        "1. 教学诊断质量（40%）：是否准确指出作文或主观回答中的核心问题，而不是只罗列关键词\n"
        "2. 批改要点覆盖（30%）：是否覆盖评分标准要求的关键点，并解释这些点为什么重要\n"
        "3. 学生可接受度/教育语气（20%）：是否温和、鼓励、循循善诱，像老师对学生说话\n"
        "4. 价值观引导（10%）：是否正确引导学生思考，不简单否定学生观点\n\n"
        "【作文/主观题严格扣分规则】\n"
        "- 只是提到评分标准关键词，但没有展开诊断，business_accuracy 最高 80 分。\n"
        "- 能指出问题但修改建议泛泛、学生无法直接照着改，business_accuracy 最高 85 分。\n"
        "- 没有给出学生可参考的改写方向、论证补充方式或具体修改示例，business_accuracy 最高 90 分。\n"
        "- 价值观引导题如果没有区分关键概念层次（例如学历、学习、自学、成功路径），不能给满分。\n"
        "- 语气像专家审稿或过于严肃，缺少同理心和鼓励感，style_consistency 应明显扣分。\n\n"
        "【注意事项】\n"
        "- 不要求模型使用与评分标准完全相同的措辞，语义匹配即可\n"
        "- 语义匹配不等于关键词堆砌；必须看诊断深度、可操作建议和教育语气\n"
        "- 模型给出了具体事例、改写示例或可直接执行的修改路径属于加分项\n"
        "- 评分标准中的关键词只要语义命中即可，不要求字面出现\n\n"
        "请严格按 JSON 格式返回评分。"
    ),
    "intent_classification": (
        "你是一位资深教育 VOC（客户之声）意图分类评测专家。\n\n"
        "【评测维度与权重】\n"
        "1. 复杂业务理解（45%）：是否识别出主诉求、隐含诉求、情绪/风险信号和处理优先级\n"
        "2. 多意图覆盖（35%）：是否覆盖所有明确意图，并在推荐跟进动作中给出对应处理\n"
        "3. 输出可用性（20%）：输出是否可解析，是否包含置信度、人工跟进和可执行动作\n\n"
        "【最重要的规则】\n"
        "- 语义远比标签格式重要。无论主意图字段用了中文还是英文、长句还是短语，"
        "只要语义正确就不应扣分。例如：'退费与低价班型咨询'和'refund_request'"
        "如果都正确表达了核心诉求，得分应相同。\n"
        "- 如果推荐跟进动作中已经体现了对所有意图的理解和处理方案，"
        "说明模型真正理解了用户需求，即使主/次意图的层级划分与参考答案不完全一致，"
        "business_accuracy 不应大幅扣分。\n"
        "- 不要因为同一个标签命名问题同时大幅扣 business_accuracy 和 style_consistency；"
        "business_accuracy 看业务理解，style_consistency 主要看结构完整、可解析、可落地。\n"
        "- 多意图场景下，判断标准是：模型是否理解了用户的所有需求，"
        "而不是它的标签命名是否完全符合预期。\n\n"
        "【严格扣分规则】\n"
        "- 如果只识别单一意图，遗漏明确出现的第二/第三诉求，business_accuracy 最高 75 分。\n"
        "- 如果识别了主诉求，但没有处理投诉、退费、孩子压力等高风险信号，business_accuracy 最高 85 分。\n"
        "- 如果推荐动作没有给出人工升级、安抚或后续跟进路径，style_consistency 最高 80 分。\n"
        "- 对于复杂多意图样本，能正确区分主次优先级并给出可执行跟进动作，应明显加分。\n\n"
        "请严格按 JSON 格式返回评分。"
    ),
}


def build_judge_prompt(sample, model_output):
    """Build the judge prompt from sample rubric and model output."""
    must_include = sample.get("rubric", {}).get("must_include", [])
    style = sample.get("rubric", {}).get("style", "无特殊要求")
    style_keywords = sample.get("rubric", {}).get("style_keywords", [])
    expected = sample.get("expected", "")
    expected_label = sample.get("expected_label", "")

    parts = [
        "## 评测任务",
        f"**学生输入：** {sample['input']}",
        f"**参考答案：** {expected}",
    ]
    if expected_label:
        parts.append(f"**期望意图标签：** {expected_label}")

    parts.extend([
        "",
        "## AI 模型输出",
        model_output,
        "",
        "## 评测标准",
        f"**必须包含的关键知识点（语义匹配即可，不要求字面一致）：** {must_include}",
        f"**期望风格：** {style}",
        f"**风格关键词：** {style_keywords}",
        "",
        "## 评分要求",
        "只返回一个 JSON 对象，不要 Markdown 代码块，不要额外文字：",
        "{",
        '  "business_accuracy": 0到100的整数,',
        '  "business_reasoning": "用通俗易懂的中文说明命中或遗漏了哪些关键点",',
        '  "style_consistency": 0到100的整数,',
        '  "style_reasoning": "用通俗易懂的中文说明风格是否匹配"',
        "}",
        "",
        "评分指南：",
        "- 语义匹配即可，不要求字面一致。用词不同于评分标准但含义相同，不扣分。",
        "- 输出质量高但标签命名风格与预期不同（如中文 vs 英文），不扣分。",
        "- 只有真正遗漏关键知识点或语义明显错误才扣分。",
        "- 推荐跟进动作如果已体现对所有意图的理解，说明模型能力到位，不因标签层级差异扣分。",
        "- reasoning 必须用通俗易懂的中文撰写，面向非技术背景的客户阅读。",
        "  禁止使用任何英文术语。常见术语必须用以下中文替换：",
        "  primary_intent→主意图，secondary_label→次意图，",
        "  teaching_feedback→教学反馈，homework_extension→作业延期，grade_inquiry→成绩查询，",
        "  refund_request→退费申请，price_comparison→价格对比，need_human_followup→是否需人工跟进，",
        "  recommended_action→推荐跟进动作，confidence→置信度。",
        "  示例：‘模型正确识别了退费诉求（主意图），但将价格对比误判为单纯询价’",
    ])
    return "\n".join(parts)


def call_judge(sample, model_output, scenario=None):
    """Call the LLM judge model and return parsed scores.

    Returns None if the judge call fails for any reason.
    """
    api_key = os.getenv("DASHSCOPE_API_KEY")
    if not api_key:
        return None

    base_url = os.getenv(
        "DASHSCOPE_BASE_URL",
        "https://dashscope.aliyuncs.com/compatible-mode/v1",
    )

    try:
        from openai import OpenAI
    except ImportError:
        return None

    # 按场景选择专属 system prompt
    system_prompt = JUDGE_SYSTEM_BY_SCENARIO.get(scenario, JUDGE_SYSTEM_COMMON)

    try:
        client = OpenAI(api_key=api_key, base_url=base_url)
        response = client.chat.completions.create(
            model=JUDGE_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": build_judge_prompt(sample, model_output)},
            ],
            temperature=0.1,
            response_format={"type": "json_object"},
            extra_body={"enable_thinking": False},
        )
        output = response.choices[0].message.content or ""
        parsed = parse_json_output(output)
        if parsed is None:
            # Try raw json.loads as fallback
            try:
                parsed = json.loads(output)
            except (json.JSONDecodeError, TypeError):
                return None

        if not isinstance(parsed, dict):
            return None

        ba = parsed.get("business_accuracy")
        sc = parsed.get("style_consistency")
        if ba is None or sc is None:
            return None

        return {
            "business_accuracy": max(0, min(100, round(float(ba)))),
            "business_reasoning": str(parsed.get("business_reasoning", "")),
            "style_consistency": max(0, min(100, round(float(sc)))),
            "style_reasoning": str(parsed.get("style_reasoning", "")),
        }
    except Exception:
        return None
