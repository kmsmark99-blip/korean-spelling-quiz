CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS questions (
    question_id INTEGER PRIMARY KEY AUTOINCREMENT,
    question_text TEXT NOT NULL,
    options TEXT NOT NULL,                  -- JSON 배열 문자열
    answer TEXT NOT NULL,
    explanation TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '맞춤법',
    difficulty TEXT NOT NULL DEFAULT '중급',
    example_sentence TEXT DEFAULT '',
    rule_summary TEXT DEFAULT '',
    source_type TEXT DEFAULT 'ai',          -- 'ai' 또는 'preset'
    generation_type TEXT DEFAULT '신규',    -- '신규', '유사', '취약점'
    reference_question_id INTEGER,
    rule_id TEXT,
    is_duplicate_checked INTEGER DEFAULT 1, -- 0: 미검사, 1: 통과
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (reference_question_id) REFERENCES questions(question_id)
);

CREATE TABLE IF NOT EXISTS records (
    record_id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    total_score INTEGER NOT NULL DEFAULT 0,
    correct_count INTEGER NOT NULL DEFAULT 0,
    wrong_count INTEGER NOT NULL DEFAULT 0,
    average_time REAL NOT NULL DEFAULT 0.0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS answer_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id INTEGER NOT NULL,
    question_id INTEGER NOT NULL,
    selected_answer TEXT DEFAULT '',
    is_correct INTEGER NOT NULL,            -- 0: 오답, 1: 정답
    category TEXT NOT NULL DEFAULT '맞춤법',
    time_taken REAL NOT NULL DEFAULT 0.0,
    is_timeout INTEGER NOT NULL DEFAULT 0,  -- 0: 정상 제출, 1: 시간 초과
    FOREIGN KEY (record_id) REFERENCES records(record_id),
    FOREIGN KEY (question_id) REFERENCES questions(question_id)
);

CREATE INDEX IF NOT EXISTS idx_questions_category ON questions(category);
CREATE INDEX IF NOT EXISTS idx_questions_difficulty ON questions(difficulty);
CREATE INDEX IF NOT EXISTS idx_answer_logs_category ON answer_logs(category);