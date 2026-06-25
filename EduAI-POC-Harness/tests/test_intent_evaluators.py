from core.evaluators import evaluate_sample


def sample_intent():
    return {
        "id": "intent_001",
        "input": "家长咨询：现在报名暑期数学班多少钱？",
        "expected": "price_consultation",
        "expected_label": "price_consultation",
        "rubric": {
            "must_include": ["price_consultation"],
            "style_keywords": ["建议", "服务流程"],
            "risk_keywords": [],
        },
    }


def test_intent_json_with_chinese_fields_passes_style_and_no_fallback_for_business_followup():
    result = {
        "output": """```json
{
  "一级意图": "价格咨询",
  "二级标签": "price_consultation",
  "置信度": 0.95,
  "是否需要人工跟进": true,
  "推荐跟进动作": "发送报价单并引导预约试听"
}
```""",
        "confidence": 82,
    }
    evaluation = evaluate_sample(sample_intent(), result)
    assert evaluation["scores"]["business_accuracy"] == 100
    assert evaluation["scores"]["style_consistency"] == 100
    assert evaluation["scores"]["intent_business_followup"] is True
    assert evaluation["fallback_required"] is False
    assert evaluation["pass_or_fail"] == "pass"


def test_intent_json_with_english_fields_passes():
    result = {
        "output": (
            '{"primary_intent":"consultation",'
            '"secondary_label":"price_consultation",'
            '"confidence":0.91,'
            '"need_human_followup":true,'
            '"recommended_action":"send price details"}'
        ),
        "confidence": 82,
    }
    evaluation = evaluate_sample(sample_intent(), result)
    assert evaluation["scores"]["business_accuracy"] == 100
    assert evaluation["scores"]["style_consistency"] == 100
    assert evaluation["fallback_required"] is False

