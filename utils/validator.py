import json
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, List, Tuple

from models.question import Question

VALID_CATEGORIES = {"맞춤법", "띄어쓰기", "표준어", "외래어"}
VALID_DIFFICULTIES = {"초급", "중급", "고급", "마스터"}


def load_valid_rule_ids(rules_path: str = "data/korean_rules.json") -> set[str]:
    path = Path(rules_path)
    if not path.exists():
        return set()
    with open(path, "r", encoding="utf-8") as f:
        rules = json.load(f)
    return {r["rule_id"] for r in rules if "rule_id" in r}


def validate_question_dict(raw: Dict, valid_rule_ids: set[str] | None = None) -> Tuple[bool, str, Question | None]:
    """AI가 반환한 단일 문제 JSON을 검증하고 Question 모델로 변환한다."""
    required_fields = [
        "question_text",
        "options",
        "answer",
        "explanation",
        "category",
        "difficulty",
    ]
    for field in required_fields:
        if field not in raw or not raw[field]:
            return False, f"필수 필드 누락: {field}", None

    options = raw["options"]
    if not isinstance(options, list) or len(options) != 4:
        return False, "선택지는 정확히 4개여야 합니다.", None

    if len(set(opt.strip() for opt in options)) != 4:
        return False, "중복된 선택지가 존재합니다.", None

    if raw["answer"] not in options:
        return False, "정답이 선택지 목록에 존재하지 않습니다.", None

    if raw["category"] not in VALID_CATEGORIES:
        return False, f"유효하지 않은 유형: {raw['category']}", None

    if raw["difficulty"] not in VALID_DIFFICULTIES:
        return False, f"유효하지 않은 난이도: {raw['difficulty']}", None

    rule_id = raw.get("rule_id")
    if valid_rule_ids and rule_id and rule_id not in valid_rule_ids:
        return False, f"존재하지 않는 rule_id: {rule_id}", None

    try:
        q = Question(**raw)
        return True, "통과", q
    except Exception as e:
        return False, f"Pydantic 검증 실패: {e}", None


def check_duplicate_or_too_similar(
    new_q: Question,
    existing_questions: List[Question],
    text_threshold: float = 0.78,
) -> Tuple[str, str]:
    """
    기존 문제와 비교해 상태를 반환한다.
    반환값: ('pass' | 'regenerate' | 'reject', 사유)
    """
    new_text = new_q.question_text.strip()
    new_opts = set(opt.strip() for opt in new_q.options)

    for ex in existing_questions:
        ex_text = ex.question_text.strip()
        ex_opts = set(opt.strip() for opt in ex.options)

        # 1. 완전 동일 문장
        if new_text == ex_text:
            return "reject", f"기존 문제와 문장이 완전히 동일함: '{ex_text}'"

        # 2. 문장 유사도 및 선택지 중복도 검사
        text_sim = SequenceMatcher(None, new_text, ex_text).ratio()
        opt_overlap = len(new_opts & ex_opts) / 4.0

        if text_sim >= text_threshold:
            return "regenerate", f"기존 문제와 문장이 지나치게 유사함 (유사도 {text_sim:.2f})"

        if text_sim >= 0.55 and opt_overlap >= 0.75:
            return "regenerate", "기존 문제의 문장 구조와 선택지가 지나치게 유사함 (단순 변형 의심)"

    return "pass", "중복 없음"