import sqlite3
from typing import Any, Dict, List, Optional


class StatisticsService:
    def __init__(self, db_path: str):
        self.db_path = db_path

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def get_top_wrong_questions(self, limit: int = 5) -> List[Dict[str, Any]]:
        """오답률이 높은 문제 Top N과 응답 횟수, 정·오답 횟수를 반환한다."""
        query = """
            SELECT
                q.question_id,
                q.question_text,
                q.category,
                q.difficulty,
                COUNT(al.log_id) AS total_attempts,
                SUM(CASE WHEN al.is_correct = 1 THEN 1 ELSE 0 END) AS correct_count,
                SUM(CASE WHEN al.is_correct = 0 THEN 1 ELSE 0 END) AS wrong_count,
                ROUND(
                    (SUM(CASE WHEN al.is_correct = 0 THEN 1 ELSE 0 END) * 100.0) / COUNT(al.log_id),
                    1
                ) AS wrong_rate
            FROM answer_logs al
            JOIN questions q ON al.question_id = q.question_id
            GROUP BY q.question_id
            HAVING total_attempts > 0
            ORDER BY wrong_rate DESC, total_attempts DESC
            LIMIT ?
        """
        with self._get_connection() as conn:
            rows = conn.execute(query, (limit,)).fetchall()
            return [dict(row) for row in rows]

    def get_category_accuracy(self, username: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
        """
        유형별(맞춤법/띄어쓰기/표준어/외래어) 정답률을 반환한다.
        username을 넘기면 해당 사용자 기준, 없으면 전체 사용자 기준으로 집계한다.
        """
        if username:
            query = """
                SELECT
                    al.category,
                    COUNT(al.log_id) AS total_attempts,
                    SUM(CASE WHEN al.is_correct = 1 THEN 1 ELSE 0 END) AS correct_count,
                    ROUND(
                        (SUM(CASE WHEN al.is_correct = 1 THEN 1 ELSE 0 END) * 100.0) / COUNT(al.log_id),
                        1
                    ) AS accuracy
                FROM answer_logs al
                JOIN records r ON al.record_id = r.record_id
                WHERE r.username = ?
                GROUP BY al.category
                ORDER BY accuracy ASC
            """
            params = (username,)
        else:
            query = """
                SELECT
                    al.category,
                    COUNT(al.log_id) AS total_attempts,
                    SUM(CASE WHEN al.is_correct = 1 THEN 1 ELSE 0 END) AS correct_count,
                    ROUND(
                        (SUM(CASE WHEN al.is_correct = 1 THEN 1 ELSE 0 END) * 100.0) / COUNT(al.log_id),
                        1
                    ) AS accuracy
                FROM answer_logs al
                GROUP BY al.category
                ORDER BY accuracy ASC
            """
            params = ()

        with self._get_connection() as conn:
            rows = conn.execute(query, params).fetchall()
            return {
                row["category"]: {
                    "total_attempts": row["total_attempts"],
                    "correct_count": row["correct_count"],
                    "accuracy": row["accuracy"],
                }
                for row in rows
            }

    def get_difficulty_accuracy(self) -> List[Dict[str, Any]]:
        """난이도별 정답률과 평균 풀이 시간을 반환한다."""
        query = """
            SELECT
                r.difficulty,
                COUNT(r.record_id) AS quiz_count,
                SUM(r.correct_count) AS total_correct,
                SUM(r.correct_count + r.wrong_count) AS total_questions,
                ROUND(
                    (SUM(r.correct_count) * 100.0) / NULLIF(SUM(r.correct_count + r.wrong_count), 0),
                    1
                ) AS accuracy,
                ROUND(AVG(r.average_time), 2) AS avg_time
            FROM records r
            GROUP BY r.difficulty
            ORDER BY accuracy DESC
        """
        with self._get_connection() as conn:
            rows = conn.execute(query).fetchall()
            return [dict(row) for row in rows]