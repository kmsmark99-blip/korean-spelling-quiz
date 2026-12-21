import sqlite3
from typing import Any, Dict, List, Optional


class RankingService:
    def __init__(self, db_path: str):
        self.db_path = db_path

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def get_rankings(
        self,
        difficulty: Optional[str] = None,
        limit: int = 10,
    ) -> List[Dict[str, Any]]:
        """
        전체 또는 난이도별 순위표를 반환한다.
        정렬 기준: 최종 점수(내림차순) -> 정답률(내림차순) -> 평균 풀이 시간(오름차순)
        """
        base_query = """
            SELECT
                r.record_id,
                r.username,
                r.difficulty,
                r.total_score,
                r.correct_count,
                r.wrong_count,
                ROUND(
                    (r.correct_count * 100.0) / NULLIF(r.correct_count + r.wrong_count, 0),
                    1
                ) AS accuracy,
                r.average_time,
                r.created_at
            FROM records r
        """
        params: tuple = ()
        if difficulty:
            base_query += " WHERE r.difficulty = ?"
            params = (difficulty,)

        base_query += """
            ORDER BY r.total_score DESC, accuracy DESC, r.average_time ASC
            LIMIT ?
        """
        params = params + (limit,)

        with self._get_connection() as conn:
            rows = conn.execute(base_query, params).fetchall()
            results = []
            for rank, row in enumerate(rows, start=1):
                item = dict(row)
                item["rank"] = rank
                results.append(item)
            return results

    def get_personal_best(self, username: str, difficulty: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """특정 사용자의 개인 최고 기록을 반환한다."""
        query = """
            SELECT
                username,
                difficulty,
                total_score,
                correct_count,
                wrong_count,
                average_time,
                created_at
            FROM records
            WHERE username = ?
        """
        params: tuple = (username,)
        if difficulty:
            query += " AND difficulty = ?"
            params = params + (difficulty,)

        query += " ORDER BY total_score DESC, average_time ASC LIMIT 1"

        with self._get_connection() as conn:
            row = conn.execute(query, params).fetchone()
            return dict(row) if row else None