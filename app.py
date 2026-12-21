import json
import sqlite3
import time
import pandas as pd
import streamlit as st

from config import DIFFICULTY_CONFIG
from database.db_manager import migrate_database
from models.question import Question
from services.feedback_generator import FeedbackGenerator
from services.quiz_generator import QuizGenerator
from services.ranking_service import RankingService
from services.recommendation_service import RecommendationService
from services.statistics_service import StatisticsService
from utils.quiz_logic import (
    get_difficulty_setting,
    get_remaining_time,
    grade_answer,
    summarize_quiz_results,
)

# --------------------------------------------------
# 1. 기본 설정 및 서비스 초기화
# --------------------------------------------------
DB_PATH = "slangquiz.db"
API_KEY = st.secrets.get("GEMINI_API_KEY", "")

st.set_page_config(
    page_title="AI 우리말 맞춤법 퀴즈",
    page_icon="📝",
    layout="wide",
)

# 기존 DB 데이터 보존 및 신규 컬럼 마이그레이션
migrate_database(DB_PATH)


@st.cache_resource
def init_services(api_key: str):
    quiz_gen = QuizGenerator(api_key=api_key) if api_key else None
    fb_gen = FeedbackGenerator(api_key=api_key) if api_key else None
    rec_service = (
        RecommendationService(db_path=DB_PATH, quiz_generator=quiz_gen)
        if quiz_gen
        else None
    )
    stats_service = StatisticsService(db_path=DB_PATH)
    rank_service = RankingService(db_path=DB_PATH)
    return quiz_gen, fb_gen, rec_service, stats_service, rank_service


quiz_gen, fb_gen, rec_service, stats_service, rank_service = init_services(API_KEY)


def save_quiz_result_to_db(
    db_path: str,
    username: str,
    difficulty: str,
    summary: dict,
    questions: list,
    answers: list,
):
    """퀴즈 완료 결과를 records, questions, answer_logs 테이블에 정확히 저장합니다."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    try:
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = {row[0] for row in cursor.fetchall()}

        # 1) users 테이블 처리 (있을 경우)
        user_id = None
        if "users" in tables:
            cursor.execute("PRAGMA table_info(users);")
            user_info = cursor.fetchall()
            user_cols = {row[1] for row in user_info}
            pk_col = next(
                (c for c in ("id", "user_id") if c in user_cols),
                next((row[1] for row in user_info if row[5] == 1), None),
            )
            if "username" in user_cols and pk_col:
                cursor.execute(
                    f"SELECT {pk_col} FROM users WHERE username = ?", (username,)
                )
                row = cursor.fetchone()
                if row:
                    user_id = row[0]
                else:
                    cursor.execute(
                        "INSERT INTO users (username) VALUES (?)", (username,)
                    )
                    user_id = cursor.lastrowid

        # 2) records 테이블 저장 (RankingService & 난이도 통계용)
        record_id = None
        if "records" in tables:
            cursor.execute("PRAGMA table_info(records);")
            r_cols = {row[1] for row in cursor.fetchall()}
            r_map = {
                "user_id": user_id,
                "username": username,
                "difficulty": difficulty,
                "total_score": summary.get("total_score", 0),
                "correct_count": summary.get("correct_count", 0),
                "wrong_count": summary.get("wrong_count", 0),
                "average_time": summary.get("average_time", 0.0),
                "accuracy": summary.get("accuracy", 0.0),
                "bonus_score": summary.get("bonus_score_sum", 0),
                "total_questions": len(questions),
            }
            insert_cols = [c for c in r_map if c in r_cols and r_map[c] is not None]
            if insert_cols:
                placeholders = ", ".join(["?"] * len(insert_cols))
                col_names = ", ".join(insert_cols)
                values = [r_map[c] for c in insert_cols]
                cursor.execute(
                    f"INSERT INTO records ({col_names}) VALUES ({placeholders})",
                    values,
                )
                record_id = cursor.lastrowid

        # 3) questions 및 answer_logs 테이블 저장 (오답 Top 5 & 유형별 정답률용)
        if "answer_logs" in tables:
            cursor.execute("PRAGMA table_info(answer_logs);")
            al_cols = {row[1] for row in cursor.fetchall()}

            q_cols = set()
            if "questions" in tables:
                cursor.execute("PRAGMA table_info(questions);")
                q_cols = {row[1] for row in cursor.fetchall()}

            for q, ans in zip(questions, answers):
                q_text = getattr(q, "question_text", "")
                q_cat = getattr(q, "category", ans.get("category", "맞춤법"))
                q_diff = getattr(q, "difficulty", difficulty)
                q_ans = getattr(q, "answer", "")
                q_exp = getattr(q, "explanation", "")
                q_opts = getattr(q, "options", [])

                # questions 테이블에서 question_id 찾거나 새로 삽입
                question_id = None
                if "questions" in tables and "question_text" in q_cols:
                    cursor.execute(
                        "SELECT question_id FROM questions WHERE question_text = ?",
                        (q_text,),
                    )
                    q_row = cursor.fetchone()
                    if q_row:
                        question_id = q_row[0]
                    else:
                        q_map = {
                            "question_text": q_text,
                            "options": json.dumps(q_opts, ensure_ascii=False),
                            "answer": q_ans,
                            "explanation": q_exp,
                            "category": q_cat,
                            "difficulty": q_diff,
                            "example_sentence": getattr(q, "example_sentence", ""),
                            "rule_summary": getattr(q, "rule_summary", ""),
                            "generation_type": getattr(q, "generation_type", "신규"),
                        }
                        q_insert_cols = [
                            c for c in q_map if c in q_cols and q_map[c] is not None
                        ]
                        if q_insert_cols:
                            placeholders = ", ".join(["?"] * len(q_insert_cols))
                            col_names = ", ".join(q_insert_cols)
                            values = [q_map[c] for c in q_insert_cols]
                            cursor.execute(
                                f"INSERT INTO questions ({col_names}) VALUES ({placeholders})",
                                values,
                            )
                            question_id = cursor.lastrowid

                # answer_logs 테이블에 응답 기록 저장
                al_map = {
                    "record_id": record_id,
                    "question_id": question_id,
                    "category": q_cat,
                    "difficulty": q_diff,
                    "selected_answer": ans.get("selected_answer", ""),
                    "is_correct": int(bool(ans.get("is_correct", False))),
                    "is_timeout": int(bool(ans.get("is_timeout", False))),
                    "time_taken": ans.get("time_taken", 0.0),
                }
                al_insert_cols = [
                    c for c in al_map if c in al_cols and al_map[c] is not None
                ]
                if al_insert_cols:
                    placeholders = ", ".join(["?"] * len(al_insert_cols))
                    col_names = ", ".join(al_insert_cols)
                    values = [al_map[c] for c in al_insert_cols]
                    cursor.execute(
                        f"INSERT INTO answer_logs ({col_names}) VALUES ({placeholders})",
                        values,
                    )

        conn.commit()
    finally:
        conn.close()


def render_ranking_table(target_diff):
    """지정된 난이도(전체는 None)의 순위표와 1위 요약을 렌더링합니다."""
    rankings = rank_service.get_rankings(difficulty=target_diff, limit=10)
    label = "전체" if target_diff is None else target_diff

    if rankings:
        top = rankings[0]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric(f"🥇 {label} 1위", top["username"])
        c2.metric("최고 점수", f"{top['total_score']}점")
        c3.metric("정답률", f"{top['accuracy']}%")
        c4.metric("평균 풀이 시간", f"{top['average_time']}초")

        st.markdown("")
        rank_df = pd.DataFrame(rankings)

        medal_map = {1: "🥇 1위", 2: "🥈 2위", 3: "🥉 3위"}
        rank_df["순위"] = rank_df["rank"].apply(lambda r: medal_map.get(r, f"{r}위"))

        display_rank_df = rank_df[
            [
                "순위",
                "username",
                "difficulty",
                "total_score",
                "correct_count",
                "wrong_count",
                "accuracy",
                "average_time",
                "created_at",
            ]
        ].rename(
            columns={
                "username": "닉네임",
                "difficulty": "난이도",
                "total_score": "최종 점수",
                "correct_count": "정답",
                "wrong_count": "오답",
                "accuracy": "정답률",
                "average_time": "평균 시간(초)",
                "created_at": "기록 일시",
            }
        )

        st.dataframe(
            display_rank_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "최종 점수": st.column_config.NumberColumn(format="%d점"),
                "정답률": st.column_config.ProgressColumn(
                    min_value=0,
                    max_value=100,
                    format="%.1f%%",
                ),
                "평균 시간(초)": st.column_config.NumberColumn(format="%.2f초"),
            },
        )
    else:
        st.info(f"아직 **{label}** 난이도의 순위 기록이 없습니다.")


# 세션 상태 초기화
if "screen" not in st.session_state:
    st.session_state.screen = "start"  # start | quiz | result
if "questions" not in st.session_state:
    st.session_state.questions = []
if "current_idx" not in st.session_state:
    st.session_state.current_idx = 0
if "answers" not in st.session_state:
    st.session_state.answers = []
if "q_start_time" not in st.session_state:
    st.session_state.q_start_time = time.time()
if "username" not in st.session_state:
    st.session_state.username = ""
if "difficulty" not in st.session_state:
    st.session_state.difficulty = "중급"
if "result_saved" not in st.session_state:
    st.session_state.result_saved = False


def reset_quiz():
    st.session_state.screen = "start"
    st.session_state.questions = []
    st.session_state.current_idx = 0
    st.session_state.answers = []
    st.session_state.q_start_time = time.time()
    st.session_state.result_saved = False


def move_to_next_or_result(result_item: dict):
    st.session_state.answers.append(result_item)
    if st.session_state.current_idx + 1 < len(st.session_state.questions):
        st.session_state.current_idx += 1
        st.session_state.q_start_time = time.time()
    else:
        st.session_state.screen = "result"
    st.rerun()


# --------------------------------------------------
# 2. 실시간 타이머 컴포넌트 (@st.fragment)
# --------------------------------------------------
@st.fragment(run_every=1)
def render_timer(current_q: Question):
    setting = get_difficulty_setting(current_q.difficulty)
    time_limit = setting["time_limit"]
    remaining = get_remaining_time(st.session_state.q_start_time, time_limit)
    progress = max(0.0, min(1.0, remaining / time_limit))

    st.progress(progress)
    if remaining <= 3:
        st.error(f"⏰ 남은 시간: {int(remaining)}초")
    else:
        st.info(f"⏱️ 남은 시간: {int(remaining)}초")

    if remaining <= 0:
        timeout_res = grade_answer(
            question=current_q,
            selected_answer="",
            time_taken=float(time_limit),
            is_timeout=True,
        )
        move_to_next_or_result(timeout_res)


# --------------------------------------------------
# 3. 헤더 및 메인 탭 구성
# --------------------------------------------------
st.title("📝 AI 기반 우리말 맞춤법 퀴즈")
st.caption("맞춤법 · 띄어쓰기 · 표준어 · 외래어 | Gemini AI 맞춤형 학습 & 분석")

if not API_KEY:
    st.warning(
        "⚠️ `st.secrets['GEMINI_API_KEY']`가 설정되지 않았습니다. Streamlit Secrets 설정을 확인해 주세요."
    )

tab_quiz, tab_ranking, tab_stats = st.tabs(
    ["🎮 퀴즈 학습", "🏆 순위표", "📊 오답 통계"]
)

# ==================================================
# TAB 1: 퀴즈 학습 (시작 / 진행 / 결과 및 오답 복습)
# ==================================================
with tab_quiz:
    # 5-1. 퀴즈 시작 화면
    if st.session_state.screen == "start":
        st.subheader("퀴즈 설정")
        col1, col2 = st.columns(2)
        with col1:
            username = st.text_input(
                "닉네임",
                value=st.session_state.username,
                placeholder="2자 이상 입력",
            )
            difficulty = st.selectbox(
                "난이도 선택",
                list(DIFFICULTY_CONFIG.keys()),
                index=1,
            )
            category_choice = st.selectbox(
                "문제 유형",
                ["전체 혼합", "맞춤법", "띄어쓰기", "표준어", "외래어"],
            )
        with col2:
            count = st.radio("문항 수", [5, 10], horizontal=True)
            learning_mode = st.selectbox(
                "학습 모드",
                ["일반 모드", "약점 집중 복습 모드", "유사 문제 학습 모드"],
            )
            setting = get_difficulty_setting(difficulty)
            st.info(
                f"⏱️ 제한 시간: **{setting['time_limit']}초** | "
                f"기본 배점: **{setting['base_score']}점** | "
                f"스피드 보너스 최대: **+{setting['max_bonus']}점**"
            )

        if st.button("🚀 퀴즈 시작하기", use_container_width=True, type="primary"):
            if len(username.strip()) < 2:
                st.error("닉네임을 2자 이상 입력해 주세요.")
            elif not quiz_gen:
                st.error("Gemini API 키가 설정되어 있어야 문제를 생성할 수 있습니다.")
            else:
                st.session_state.username = username.strip()
                st.session_state.difficulty = difficulty
                selected_cat = (
                    None if category_choice == "전체 혼합" else category_choice
                )

                with st.spinner("Gemini AI가 맞춤법 문제를 생성하고 있습니다..."):
                    if learning_mode == "약점 집중 복습 모드" and rec_service:
                        rec_result = rec_service.generate_weakness_quiz(
                            username=st.session_state.username,
                            difficulty=difficulty,
                            count=count,
                        )
                        questions = rec_result["questions"]
                        if rec_result["weak_categories"]:
                            st.toast(
                                f"취약 유형 집중 출제: {', '.join(rec_result['weak_categories'])}"
                            )
                    elif learning_mode == "유사 문제 학습 모드" and rec_service:
                        wrong_qs = rec_service.get_recent_wrong_questions(
                            st.session_state.username, limit=1
                        )
                        if wrong_qs:
                            questions = rec_service.generate_similar_from_wrong(
                                username=st.session_state.username,
                                reference_question=wrong_qs[0],
                                difficulty=difficulty,
                                count=count,
                            )
                        else:
                            questions = quiz_gen.generate_questions(
                                difficulty=difficulty,
                                count=count,
                                category=selected_cat,
                                generation_type="신규",
                            )
                    else:
                        questions = quiz_gen.generate_questions(
                            difficulty=difficulty,
                            count=count,
                            category=selected_cat,
                            generation_type="신규",
                        )

                if questions:
                    st.session_state.questions = questions
                    st.session_state.current_idx = 0
                    st.session_state.answers = []
                    st.session_state.q_start_time = time.time()
                    st.session_state.result_saved = False
                    st.session_state.screen = "quiz"
                    st.rerun()
                else:
                    st.error("문제 생성에 실패했습니다. 잠시 후 다시 시도해 주세요.")

    # 5-2. 퀴즈 진행 화면
    elif st.session_state.screen == "quiz":
        idx = st.session_state.current_idx
        total = len(st.session_state.questions)
        q: Question = st.session_state.questions[idx]

        st.progress((idx + 1) / total, text=f"진행률: {idx + 1} / {total} 문항")
        st.markdown(f"**[{q.difficulty} · {q.category}]** ({q.generation_type} 문제)")

        # 실시간 타이머
        render_timer(q)

        st.subheader(f"Q{idx + 1}. {q.question_text}")
        selected = st.radio(
            "정답을 선택하세요:",
            q.options,
            index=None,
            key=f"q_radio_{idx}",
        )

        col_sub, col_quit = st.columns([3, 1])
        with col_sub:
            if st.button("✅ 답안 제출", use_container_width=True, type="primary"):
                if selected is None:
                    st.warning("선택지를 먼저 골라주세요.")
                else:
                    elapsed = time.time() - st.session_state.q_start_time
                    res = grade_answer(
                        question=q,
                        selected_answer=selected,
                        time_taken=elapsed,
                        is_timeout=False,
                    )
                    move_to_next_or_result(res)
        with col_quit:
            if st.button("중단", use_container_width=True):
                reset_quiz()
                st.rerun()

    # 5-3 & 5-4. 퀴즈 결과 분석 및 상세 오답 복습 화면
    elif st.session_state.screen == "result":
        summary = summarize_quiz_results(st.session_state.answers)

        # 결과 화면 최초 진입 시 1회만 DB에 저장
        if not st.session_state.result_saved:
            try:
                save_quiz_result_to_db(
                    db_path=DB_PATH,
                    username=st.session_state.username,
                    difficulty=st.session_state.difficulty,
                    summary=summary,
                    questions=st.session_state.questions,
                    answers=st.session_state.answers,
                )
                st.session_state.result_saved = True
                st.toast("✅ 퀴즈 결과가 순위표 및 오답 통계에 저장되었습니다.")
            except Exception as e:
                st.error(f"결과 DB 저장 중 오류 발생: {e}")

        st.subheader(f"🎉 {st.session_state.username}님의 퀴즈 결과")

        m1, m2, m3, m4 = st.columns(4)
        m1.metric(
            "최종 점수",
            f"{summary['total_score']}점",
            f"보너스 +{summary['bonus_score_sum']}점",
        )
        m2.metric(
            "정답 / 오답",
            f"{summary['correct_count']} / {summary['wrong_count']}",
        )
        m3.metric("정답률", f"{summary['accuracy']}%")
        m4.metric("평균 풀이 시간", f"{summary['average_time']}초")

        # AI 학습 총평
        if fb_gen:
            cat_stats = {}
            for ans in st.session_state.answers:
                cat = ans["category"]
                if cat not in cat_stats:
                    cat_stats[cat] = {"total": 0, "correct": 0}
                cat_stats[cat]["total"] += 1
                if ans["is_correct"]:
                    cat_stats[cat]["correct"] += 1

            weak_cats = [
                c
                for c, v in cat_stats.items()
                if (v["correct"] / v["total"]) < 0.7
            ]
            ai_summary = fb_gen.generate_quiz_summary_feedback(
                username=st.session_state.username,
                difficulty=st.session_state.difficulty,
                summary=summary,
                category_stats=cat_stats,
                wrong_categories=weak_cats,
            )
            st.info(f"🤖 **AI 학습 총평**\n\n{ai_summary}")

        st.divider()
        st.subheader("📖 상세 오답 복습")
        only_wrong = st.checkbox("틀린 문제만 모아보기", value=True)

        for i, (q, ans) in enumerate(
            zip(st.session_state.questions, st.session_state.answers), start=1
        ):
            if only_wrong and ans["is_correct"]:
                continue

            status_badge = (
                "✅ 정답"
                if ans["is_correct"]
                else ("⏰ 시간 초과" if ans["is_timeout"] else "❌ 오답")
            )
            with st.expander(f"Q{i}. [{q.category}] {q.question_text} — {status_badge}"):
                st.write(f"- **내 선택:** {ans['selected_answer'] or '(미선택)'}")
                st.write(f"- **정답:** `{q.answer}`")
                if fb_gen:
                    detail = fb_gen.generate_detailed_explanation(
                        question=q,
                        selected_answer=ans["selected_answer"],
                        is_timeout=ans["is_timeout"],
                    )
                    st.write(f"- **정답 이유:** {detail.get('reason', q.explanation)}")
                    if detail.get("core_rule"):
                        st.write(f"- **핵심 규칙:** {detail['core_rule']}")
                    if detail.get("example_sentence"):
                        st.write(f"- **올바른 예문:** {detail['example_sentence']}")
                else:
                    st.write(f"- **해설:** {q.explanation}")

        if st.button("🔄 새 퀴즈 풀기", use_container_width=True, type="primary"):
            reset_quiz()
            st.rerun()

# ==================================================
# TAB 2: 순위표 (난이도별 탭 분리)
# ==================================================
with tab_ranking:
    st.subheader("🏆 사용자 순위표")
    diff_keys = list(DIFFICULTY_CONFIG.keys())
    tab_labels = ["전체"] + diff_keys
    rank_subtabs = st.tabs(tab_labels)

    with rank_subtabs[0]:
        render_ranking_table(None)

    for subtab, diff_name in zip(rank_subtabs[1:], diff_keys):
        with subtab:
            render_ranking_table(diff_name)

# ==================================================
# TAB 3: 오답 통계
# ==================================================
with tab_stats:
    st.subheader("📊 오답 통계 및 유형별 정답률")

    # 1) 오답률이 높은 문제 Top 5
    st.markdown("#### 🚨 오답률이 높은 문제 Top 5")
    top_wrong = stats_service.get_top_wrong_questions(limit=5)
    if top_wrong:
        wrong_df = pd.DataFrame(top_wrong)[
            [
                "question_text",
                "category",
                "difficulty",
                "total_attempts",
                "correct_count",
                "wrong_count",
                "wrong_rate",
            ]
        ].rename(
            columns={
                "question_text": "문제 내용",
                "category": "유형",
                "difficulty": "난이도",
                "total_attempts": "풀이 수",
                "correct_count": "정답",
                "wrong_count": "오답",
                "wrong_rate": "오답률",
            }
        )

        st.dataframe(
            wrong_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "문제 내용": st.column_config.TextColumn(width="large"),
                "오답률": st.column_config.ProgressColumn(
                    min_value=0,
                    max_value=100,
                    format="%.1f%%",
                ),
            },
        )
    else:
        st.info("아직 통계 데이터가 충분하지 않습니다.")

    st.divider()

    # 2) 유형별 정답률
    st.markdown("#### 🎯 유형별 정답률")
    cat_acc = stats_service.get_category_accuracy()
    if cat_acc:
        # 상단 유형별 요약 카드
        cat_cols = st.columns(len(cat_acc))
        for col, (cat_name, stats) in zip(cat_cols, cat_acc.items()):
            col.metric(
                label=f"{cat_name} 정답률",
                value=f"{stats['accuracy']}%",
                delta=f"{stats['correct_count']} / {stats['total_attempts']} 문항 정답",
                delta_color="off",
            )

        st.markdown("")
        cat_rows = [
            {
                "유형": cat_name,
                "풀이 수": stats["total_attempts"],
                "정답 수": stats["correct_count"],
                "정답률": stats["accuracy"],
            }
            for cat_name, stats in cat_acc.items()
        ]
        cat_df = pd.DataFrame(cat_rows)

        col_table, col_chart = st.columns([1.2, 1])
        with col_table:
            st.dataframe(
                cat_df,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "정답률": st.column_config.ProgressColumn(
                        min_value=0,
                        max_value=100,
                        format="%.1f%%",
                    ),
                },
            )
        with col_chart:
            st.bar_chart(
                cat_df.set_index("유형")["정답률"],
                use_container_width=True,
            )
    else:
        st.info("유형별 기록이 아직 없습니다.")