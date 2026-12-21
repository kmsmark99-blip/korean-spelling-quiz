import json
import sqlite3
from typing import Any, Dict, List, Optional

from models.question import Question
from services.quiz_generator import QuizGenerator
from services.statistics_service import StatisticsService


class RecommendationService:
    def __init__(self, db_path: str, quiz_generator: QuizGenerator):
        self.db_path = db_path
        self.quiz_generator = quiz_generator
        self.stats_service = StatisticsService(db_path)

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def get_weak_categories(
        self,
        username: str,
        threshold: float = 70.0,
        top_n: int = 2,
    ) -> List[str]:
        """
        사용자의 유형별 정답률을 분석해 취약 유형을 반환한다.
        정답률이 threshold 미만인 유형을 낮은 순으로 최대 top_n개 반환한다.
        """
        cat_stats = self.stats_service.get_category_accuracy(username=username)
        if not cat_stats:
            return []

        weak = [
            (cat, info["accuracy"])
            for cat, info in cat_stats.items()
            if info["total_attempts"] > 0 and info["accuracy"] < threshold
        ]
        weak.sort(key=lambda x: x[1])

        if weak:
            return [cat for cat, _ in weak[:top_n]]

        # 모든 유형이 기준 이상이면 가장 정답률이 낮은 유형 1개 반환
        sorted_all = sorted(cat_stats.items(), key=lambda x: x[1]["accuracy"])
        return [sorted_all[0][0]] if sorted_all else []

    def get_recent_wrong_questions(
        self,
        username: str,
        limit: int = 5,
    ) -> List[Question]:
        """사용자가 최근에 틀린 문제를 중복 없이 추출한다."""
        query = """
            SELECT DISTINCT
                q.question_id,
                q.question_text,
                q.options,
                q.answer,
                q.explanation,
                q.category,
                q.difficulty,
                q.example_sentence,
                q.rule_summary,
                q.source_type,
                q.generation_type,
                q.reference_question_id,
                q.rule_id
            FROM answer_logs al
            JOIN records r ON al.record_id = r.record_id
            JOIN questions q ON al.question_id = q.question_id
            WHERE r.username = ? AND al.is_correct = 0
            ORDER BY al.log_id DESC
            LIMIT ?
        """
        questions: List[Question] = []
        with self._get_connection() as conn:
            rows = conn.execute(query, (username, limit)).fetchall()
            for row in rows:
                data = dict(row)
                data["options"] = json.loads(data["options"]) if isinstance(data["options"], str) else data["options"]
                questions.append(Question(**data))
        return questions

    def generate_weakness_quiz(
        self,
        username: str,
        difficulty: str = "중급",
        count: int = 5,
        existing_questions: Optional[List[Question]] = None,
        fallback_questions: Optional[List[Question]] = None,
    ) -> Dict[str, Any]:
        """
        사용자의 취약 유형을 분석해 Gemini AI로 '취약점 집중 문제'를 생성한다.
        """
        weak_categories = self.get_weak_categories(username=username)
        generated = self.quiz_generator.generate_questions(
            difficulty=difficulty,
            count=count,
            generation_type="취약점",
            weak_categories=weak_categories if weak_categories else None,
            existing_questions=existing_questions,
            fallback_questions=fallback_questions,
        )
        return {
            "weak_categories": weak_categories,
            "questions": generated,
        }

    def generate_similar_from_wrong(
        self,
        username: str,
        reference_question: Question,
        difficulty: Optional[str] = None,
        count: int = 1,
        existing_questions: Optional[List[Question]] = None,
    ) -> List[Question]:
        """
        과거 오답 문제의 핵심 규칙을 유지하면서 문장·상황·선택지를 새롭게 구성한
        '유사 문제'를 생성한다.
        """
        target_difficulty = difficulty or reference_question.difficulty
        return self.quiz_generator.generate_questions(
            difficulty=target_difficulty,
            count=count,
            category=reference_question.category,
            generation_type="유사",
            reference_question=reference_question,
            existing_questions=existing_questions,
        )