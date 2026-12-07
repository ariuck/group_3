"""판정 규칙 (STEP 02 · DecisionRule).

- review_threshold 미만 검출은 버린다 (저장 안 함)
- 사용 중지 클래스(is_enabled=False, 예: 4번 고무장갑)가 저장 기준 이상 → 판정보류(UNKNOWN)
- 이물 클래스가 ng_threshold 이상 → NG
- review_threshold ~ ng_threshold 미만 → 판정보류(UNKNOWN)
- 우선순위: NG > UNKNOWN > OK (NG 박스가 하나라도 있으면 배제 대상)
"""
from dataclasses import dataclass, field


@dataclass
class Box:
    class_id: int
    confidence: float
    bbox: tuple = (0.0, 0.0, 0.0, 0.0)


@dataclass
class Verdict:
    decision: str
    confidence: float | None
    predicted_label: str
    reasons: list = field(default_factory=list)
    saved: list = field(default_factory=list)  # DetectionResult 로 저장할 Box


def decide(boxes, rule, classes) -> Verdict:
    """boxes: Box 목록, rule: DecisionRule, classes: {class_id: DetectionClass}."""
    saved = sorted(
        (b for b in boxes if b.confidence >= rule.review_threshold),
        key=lambda b: b.confidence,
        reverse=True,
    )
    reasons, has_ng, has_review = [], False, False
    for b in saved:
        cls = classes[b.class_id]
        if not cls.is_enabled:
            has_review = True
            reasons.append(f"DISABLED_CLASS:{b.class_id}:{b.confidence:.2f}")
        elif cls.is_defect and b.confidence >= rule.ng_threshold:
            has_ng = True
            reasons.append(f"NG_BOX:{b.class_id}:{b.confidence:.2f}")
        else:
            has_review = True
            reasons.append(f"REVIEW_BOX:{b.class_id}:{b.confidence:.2f}")
    decision = "NG" if has_ng else "UNKNOWN" if has_review else "OK"
    top = saved[0] if saved else None
    return Verdict(
        decision=decision,
        confidence=top.confidence if top else None,
        predicted_label=classes[top.class_id].class_name if top else "normal",
        reasons=reasons,
        saved=saved,
    )
