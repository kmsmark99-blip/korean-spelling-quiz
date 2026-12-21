import sqlite3
from pathlib import Path

from services.ranking_service import RankingService


def _setup_test_db(tmp_path: Path) -> str:
    db_file = tmp_path / "test_quiz.db"
    conn = sqlite3.connect(db_file)
    conn.executescript(
        """
        CREATE TABLE records (
            record_id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            difficulty TEXT NOT NULL,
            total_score INTEGER NOT NULL DEFAULT 0,
            correct_count INTEGER NOT NULL DEFAULT 0,
            wrong_count INTEGER NOT NULL DEFAULT 0,
            average_time REAL NOT NULL DEFAULT 0.0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        INSERT INTO records (username, difficulty, total_score, correct_count, wrong_count, average_time)
        VALUES
            ('철수', '중급', 80, 4, 1, 6.5),
            ('영희', '중급', 80, 4, 1, 4.2),
            ('민수', '고급', 100, 5, 0, 5.0);
        """
    )
    conn.commit()
    conn.close()
    return str(db_file)


def test_ranking_tiebreaker_by_average_time(tmp_path: Path):
    db_path = _setup_test_db(tmp_path)
    service = RankingService(db_path)

    rankings = service.get_rankings(difficulty="중급", limit=10)
    assert len(rankings) == 2
    # 동점(80점)일 때 평균 풀이 시간이 짧은 '영희'가 1위여야 함
    assert rankings[0]["username"] == "영희"
    assert rankings[0]["rank"] == 1
    assert rankings[1]["username"] == "철수"
    assert rankings[1]["rank"] == 2


def test_get_personal_best(tmp_path: Path):
    db_path = _setup_test_db(tmp_path)
    service = RankingService(db_path)

    best = service.get_personal_best("민수", difficulty="고급")
    assert best is not None
    assert best["total_score"] == 100