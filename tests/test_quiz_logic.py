from models.question import Question
from utils.quiz_logic import calculate_speed_bonus, grade_answer, summarize_quiz_results


def _sample_question(difficulty: str = "중급") -> Question:
    return Question(
        question_id=1,
        question_text="다음 중 맞춤법이 올바른 표현은?",
        options=["할께요", "할게요", "할깨요", "할게여"],
        answer="할게요",
        explanation="화자의 약속을 나타내는 종결 어미는 '-(으)ㄹ게'입니다.",
        category="맞춤법",
        difficulty=difficulty,
    )


def test_grade_correct_with_bonus():
    q = _sample_question("중급")
    res = grade_answer(q, selected_answer="할게요", time_taken=5.0, is_timeout=False)
    assert res["is_correct"] is True
    assert res["base_score"] == 15
    assert res["bonus_score"] > 0
    assert res["total_score"] == res["base_score"] + res["bonus_score"]


def test_grade_timeout_is_wrong_with_no_bonus():
    q = _sample_question("중급")
    res = grade_answer(q, selected_answer="할게요", time_taken=15.0, is_timeout=True)
    assert res["is_correct"] is False
    assert res["selected_answer"] == ""
    assert res["base_score"] == 0
    assert res["bonus_score"] == 0


def test_summarize_quiz_results():
    q = _sample_question("초급")
    r1 = grade_answer(q, "할게요", 4.0, False)
    r2 = grade_answer(q, "할께요", 6.0, False)
    summary = summarize_quiz_results([r1, r2])
    assert summary["total_count"] == 2
    assert summary["correct_count"] == 1
    assert summary["wrong_count"] == 1
    assert summary["accuracy"] == 50.0