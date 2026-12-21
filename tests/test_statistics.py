import sqlite3
from pathlib import Path

from services.statistics_service import StatisticsService


def _setup_stats_db(tmp_path: Path) -> str:
    db_file = tmp_path / "test_stats.db"
    conn = sqlite3.connect(db_file)
    conn.executescript(
        """
        CREATE TABLE questions (
            question_id INTEGER PRIMARY KEY,
            question_text TEXT NOT NULL,
            category TEXT NOT NULL,
            difficulty TEXT NOT NULL
        );
        CREATE TABLE records (
            record_id INTEGER PRIMARY KEY,
            username TEXT NOT NULL,
            difficulty TEXT NOT NULL,
            total_score INTEGER NOT NULL,
            correct_count INTEGER NOT NULL,
            wrong_count INTEGER NOT NULL,
            average_time REAL NOT NULL
        );
        CREATE TABLE answer_logs (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            record_id INTEGER NOT NULL,
            question_id INTEGER NOT NULL,
            is_correct INTEGER NOT NULL,
            category TEXT NOT NULL
        );

        INSERT INTO questions VALUES
            (1, '띄어쓰기가 맞는 문장은?', '띄어쓰기', '중급'),
            (2, '맞춤법이 맞는 단어는?', '맞춤법', '초급');

        INSERT INTO records VALUES
            (1, '영희', '중급', 50, 2, 2, 7.0);

        INSERT INTO answer_logs (record_id, question_id, is_correct, category) VALUES
            (1, 1, 0, '띄어쓰기'),
            (1, 1, 0, '띄어쓰기'),
            (1, 2, 1, '맞춤법'),
            (1, 2, 1, '맞춤법');
        """
    )
    conn.commit()
    conn.close()
    return str(db_file)


def test_top_wrong_questions(tmp_path: Path):
    db_path = _setup_stats_db(tmp_path)
    stats = StatisticsService(db_path)

    top_wrong = stats.get_top_wrong_questions(limit=5)
    assert len(top_wrong) >= 1
    assert top_wrong[0]["question_id"] == 1
    assert top_wrong[0]["wrong_rate"] == 100.0


def test_category_accuracy(tmp_path: Path):
    db_path = _setup_stats_db(tmp_path)
    stats = StatisticsService(db_path)

    cat_acc = stats.get_category_accuracy(username="영희")
    assert cat_acc["띄어쓰기"]["accuracy"] == 0.0
    assert cat_acc["맞춤법"]["accuracy"] == 100.0


def test_difficulty_accuracy(tmp_path: Path):
    db_path = _setup_stats_db(tmp_path)
    stats = StatisticsService(db_path)

    diff_acc = stats.get_difficulty_accuracy()
    assert len(diff_acc) == 1
    assert diff_acc[0]["difficulty"] == "중급"
    assert diff_acc[0]["accuracy"] == 50.0