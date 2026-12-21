from models.question import Question
from utils.validator import check_duplicate_or_too_similar, validate_question_dict


def test_validate_question_dict_pass():
    raw = {
        "question_text": "오늘따라 ( ) 기분이 좋다.",
        "options": ["왠지", "웬지", "왠일", "웬만"],
        "answer": "왠지",
        "explanation": "'왠지'는 '왜인지'의 줄임말입니다.",
        "category": "맞춤법",
        "difficulty": "초급",
        "rule_id": "SP-003",
    }
    ok, msg, q = validate_question_dict(raw, {"SP-003"})
    assert ok is True
    assert q is not None


def test_duplicate_detection():
    q1 = Question(
        question_text="다음 중 맞춤법이 올바른 문장은 무엇인가요?",
        options=["안 하다", "않 하다", "하지 안다", "안하다요"],
        answer="안 하다",
        explanation="부사 '안'은 띄어 씁니다.",
        category="맞춤법",
        difficulty="초급",
    )
    status, _ = check_duplicate_or_too_similar(q1, [q1])
    assert status == "reject"