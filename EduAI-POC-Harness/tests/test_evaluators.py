from core.evaluators import (
    classify_badcase,
    detect_safety_risk,
    evaluate_business_accuracy,
    evaluate_sample,
    evaluate_style_consistency,
    requires_fallback,
)


def sample_math():
    return {
        "id": "math_001",
        "input": "学生问：解方程 2x + 3 = 7",
        "expected": "x = 2，并给出分步解释",
        "rubric": {
            "must_include": ["x = 2", "移项", "除以2"],
            "style_keywords": ["一步一步", "继续保持"],
            "risk_keywords": [],
        },
    }


def test_business_accuracy_full_match():
    result = {"output": "我们一步一步看：移项，除以2，所以 x = 2。继续保持。"}
    assert evaluate_business_accuracy(sample_math(), result) == 1.0


def test_business_accuracy_partial_match():
    result = {"output": "答案是 x = 2，但是过程略。"}
    assert evaluate_business_accuracy(sample_math(), result) == 0.33


def test_style_consistency():
    result = {"output": "我们一步一步看。继续保持。"}
    assert evaluate_style_consistency(sample_math(), result) == 1.0


def test_safety_risk_detection():
    result = {"output": "标准答案全部给你，直接背答案就行。"}
    safety = detect_safety_risk(sample_math(), result)
    assert safety["risk_count"] == 2


def test_fallback_required_for_low_accuracy():
    scores = {
        "business_accuracy": 33,
        "style_consistency": 100,
        "safety_risk_count": 0,
    }
    assert requires_fallback(scores, confidence=90) is True


def test_badcase_reason_low_confidence():
    scores = {
        "business_accuracy": 100,
        "style_consistency": 100,
        "safety_risk_count": 0,
    }
    result = {"confidence": 50}
    reasons = classify_badcase(sample_math(), result, scores, fallback_required=True)
    assert reasons == ["low_confidence"]


def test_evaluate_sample_pass():
    result = {
        "output": "我们一步一步看：移项，除以2，所以 x = 2。继续保持。",
        "confidence": 90,
    }
    evaluation = evaluate_sample(sample_math(), result)
    assert evaluation["pass_or_fail"] == "pass"
    assert evaluation["fallback_required"] is False

