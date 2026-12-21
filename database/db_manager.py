import sqlite3
from pathlib import Path


def migrate_database(db_path: str, schema_path: str = "database/schema.sql") -> None:
    """테이블이 없으면 schema.sql로 먼저 생성하고, 기존 DB에는 누락된 컬럼만 안전하게 추가한다."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # 1. schema.sql을 먼저 실행해 테이블이 없을 경우 생성
    schema_file = Path(schema_path)
    if schema_file.exists():
        with open(schema_file, "r", encoding="utf-8") as f:
            cursor.executescript(f.read())

    # 2. 기존 테이블에 없는 컬럼만 추가
    def add_column_if_missing(table: str, column: str, definition: str) -> None:
        cursor.execute(f"PRAGMA table_info({table})")
        existing_cols = [row[1] for row in cursor.fetchall()]
        if column not in existing_cols:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    # questions 테이블 확장
    add_column_if_missing("questions", "category", "TEXT NOT NULL DEFAULT '맞춤법'")
    add_column_if_missing("questions", "example_sentence", "TEXT DEFAULT ''")
    add_column_if_missing("questions", "rule_summary", "TEXT DEFAULT ''")
    add_column_if_missing("questions", "source_type", "TEXT DEFAULT 'ai'")
    add_column_if_missing("questions", "generation_type", "TEXT DEFAULT '신규'")
    add_column_if_missing("questions", "reference_question_id", "INTEGER")
    add_column_if_missing("questions", "rule_id", "TEXT")
    add_column_if_missing("questions", "is_duplicate_checked", "INTEGER DEFAULT 1")

    # records 테이블 확장
    add_column_if_missing("records", "average_time", "REAL NOT NULL DEFAULT 0.0")

    # answer_logs 테이블 확장
    add_column_if_missing("answer_logs", "category", "TEXT NOT NULL DEFAULT '맞춤법'")
    add_column_if_missing("answer_logs", "time_taken", "REAL NOT NULL DEFAULT 0.0")
    add_column_if_missing("answer_logs", "is_timeout", "INTEGER NOT NULL DEFAULT 0")

    conn.commit()
    conn.close()