import time
from typing import Dict, Any

from config import DIFFICULTY_CONFIG
from models.question import Question


def get_difficulty_setting(difficulty: str) -> Dict[str, int]:
    """난이도에 따른 제한 시간, 기본 배점, 최대 보너스 점수를 반환한다."""
    return DIFFICULTY_CONFIG.get(difficulty, DIFFICULTY_CONFIG["중급"])


def get_remaining_time(start_time: float, time_limit: int) -> float:
    """시작 시각과 제한 시간을 기준으로 남은 시간(초)을 반환한다."""
    elapsed = time.time() - start_time
    return max(0.0, time_limit - elapsed)


def calculate_speed_bonus(
    is_correct: bool,
    is_timeout: bool,
    time_taken: float,
    time_limit: int,
    max_bonus: int,
) -> int:
    """
    정답을 시간 내에 맞힌 경우 남은 시간 비율에 따라 스피드 보너스 점수를 계산한다.
    오답이거나 시간 초과인 경우 보너스는 0점이다.
    """
    if not is_correct or is_timeout or time_limit <= 0:
        return 0

    remaining = max(0.0, time_limit - time_taken)
    ratio = remaining / time_limit
    return int(round(max_bonus * ratio))


def grade_answer(
    question: Question,
    selected_answer: str,
    time_taken: float,
    is_timeout: bool = False,
) -> Dict[str, Any]:
    """
    단일 문제에 대한 자동 채점 결과를 반환한다.
    기본 점수와 스피드 보너스 점수를 구분해 계산하며 시간 초과 시 자동 오답 처리한다.
    """
    setting = get_difficulty_setting(question.difficulty)
    time_limit = setting["time_limit"]
    base_score_unit = setting["base_score"]
    max_bonus = setting["max_bonus"]

    # 풀이 시간은 0 ~ 제한 시간 범위로 보정
    clamped_time = min(max(0.0, round(time_taken, 2)), float(time_limit))

    if is_timeout:
        is_correct = False
        final_selected = ""
    else:
        final_selected = selected_answer.strip()
        is_correct = final_selected == question.answer.strip()

    base_score = base_score_unit if is_correct else 0
    bonus_score = calculate_speed_bonus(
        is_correct=is_correct,
        is_timeout=is_timeout,
        time_taken=clamped_time,
        time_limit=time_limit,
        max_bonus=max_bonus,
    )

    return {
        "question_id": question.question_id,
        "selected_answer": final_selected,
        "is_correct": is_correct,
        "is_timeout": is_timeout,
        "category": question.category,
        "time_taken": clamped_time,
        "base_score": base_score,
        "bonus_score": bonus_score,
        "total_score": base_score + bonus_score,
    }


def summarize_quiz_results(answer_results: list[Dict[str, Any]]) -> Dict[str, Any]:
    """한 번의 퀴즈 세션 결과를 집계한다."""
    total_count = len(answer_results)
    if total_count == 0:
        return {
            "total_count": 0,
            "correct_count": 0,
            "wrong_count": 0,
            "timeout_count": 0,
            "accuracy": 0.0,
            "base_score_sum": 0,
            "bonus_score_sum": 0,
            "total_score": 0,
            "average_time": 0.0,
        }

    correct_count = sum(1 for r in answer_results if r["is_correct"])
    timeout_count = sum(1 for r in answer_results if r["is_timeout"])
    wrong_count = total_count - correct_count
    base_score_sum = sum(r["base_score"] for r in answer_results)
    bonus_score_sum = sum(r["bonus_score"] for r in answer_results)
    avg_time = round(sum(r["time_taken"] for r in answer_results) / total_count, 2)

    return {
        "total_count": total_count,
        "correct_count": correct_count,
        "wrong_count": wrong_count,
        "timeout_count": timeout_count,
        "accuracy": round((correct_count / total_count) * 100, 1),
        "base_score_sum": base_score_sum,
        "bonus_score_sum": bonus_score_sum,
        "total_score": base_score_sum + bonus_score_sum,
        "average_time": avg_time,
    }