import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types

from models.question import Question


class FeedbackGenerator:
    def __init__(self, api_key: str, model_name: str = "gemini-2.5-flash"):
        self.client = genai.Client(api_key=api_key)
        self.model_name = model_name
        self.rules_by_id = self._load_rules_map("data/korean_rules.json")
        self._explanation_cache: Dict[str, Dict[str, Any]] = {}

    def _load_rules_map(self, path_str: str) -> Dict[str, dict]:
        path = Path(path_str)
        if not path.exists():
            return {}
        with open(path, "r", encoding="utf-8") as f:
            rules = json.load(f)
        return {r["rule_id"]: r for r in rules if "rule_id" in r}

    def generate_detailed_explanation(
        self,
        question: Question,
        selected_answer: str,
        is_timeout: bool = False,
    ) -> Dict[str, Any]:
        """
        단일 문제에 대한 구조화된 AI 상세 해설을 생성한다.
        동일한 문제·선택지 조합은 캐싱해 불필요한 API 호출을 줄인다.
        """
        cache_key = f"{question.question_text}|{selected_answer}|{'timeout' if is_timeout else 'normal'}"
        if cache_key in self._explanation_cache:
            return self._explanation_cache[cache_key]

        rule_info = self.rules_by_id.get(question.rule_id or "", {})
        user_status = "시간 초과(미선택)" if is_timeout else f"사용자 선택: '{selected_answer}'"

        prompt = f"""
너는 국립국어원 한글 맞춤법과 표준어 규정에 정통한 친절한 국어 교사야.
아래 문제에 대해 학습자가 이해하기 쉽도록 상세 해설을 작성해.

[문제 정보]
- 문제: {question.question_text}
- 선택지: {json.dumps(question.options, ensure_ascii=False)}
- 정답: {question.answer}
- {user_status}
- 문제 유형: {question.category} / 난이도: {question.difficulty}
- 기존 기본 해설: {question.explanation}
- 참고 규칙 데이터: {json.dumps(rule_info, ensure_ascii=False)}

[작성 규칙]
반드시 아래 JSON 형식으로만 응답할 것.
{{
  "answer": "{question.answer}",
  "reason": "정답이 올바른 이유를 핵심만 명확하게 설명",
  "core_rule": "적용되는 맞춤법/띄어쓰기/표준어/외래어 규정 설명",
  "example_sentence": "일상에서 바로 써먹을 수 있는 올바른 예문",
  "wrong_options_analysis": {{
    "오답보기텍스트": "해당 보기가 틀린 이유"
  }}
}}
"""

        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.3,
                ),
            )
            result = json.loads(response.text)
            if not isinstance(result, dict):
                raise ValueError("해설 응답이 JSON 객체 형식이 아닙니다.")
        except Exception:
            # API 실패 시 기본 데이터로 안전하게 폴백
            result = {
                "answer": question.answer,
                "reason": question.explanation or "기준 맞춤법 규정에 따른 올바른 표기입니다.",
                "core_rule": question.rule_summary or rule_info.get("principle", ""),
                "example_sentence": question.example_sentence or (
                    rule_info.get("examples", [""])[0] if rule_info.get("examples") else ""
                ),
                "wrong_options_analysis": {},
            }

        self._explanation_cache[cache_key] = result
        return result

    def generate_quiz_summary_feedback(
        self,
        username: str,
        difficulty: str,
        summary: Dict[str, Any],
        category_stats: Dict[str, Dict[str, Any]],
        wrong_categories: Optional[List[str]] = None,
    ) -> str:
        """
        퀴즈 결과와 유형별 정답률을 바탕으로 개인화된 AI 학습 총평을 생성한다.
        """
        weak_text = ", ".join(wrong_categories) if wrong_categories else "없음"

        prompt = f"""
너는 우리말 맞춤법 학습 코치야.
아래 사용자의 퀴즈 결과를 바탕으로 격려와 구체적인 학습 조언이 담긴 3~4문장의 총평을 작성해.

[학습 결과]
- 닉네임: {username}
- 난이도: {difficulty}
- 총점: {summary.get('total_score', 0)}점 (기본 {summary.get('base_score_sum', 0)}점 + 보너스 {summary.get('bonus_score_sum', 0)}점)
- 정답률: {summary.get('accuracy', 0.0)}% ({summary.get('correct_count', 0)}/{summary.get('total_count', 0)})
- 평균 풀이 시간: {summary.get('average_time', 0.0)}초
- 시간 초과 문항 수: {summary.get('timeout_count', 0)}개
- 유형별 현황: {json.dumps(category_stats, ensure_ascii=False)}
- 취약 유형: {weak_text}

[작성 원칙]
- 과장된 표현 없이 따뜻하고 명확한 학습 피드백으로 작성할 것.
- 잘한 점 1가지, 보완할 취약 유형 및 학습 팁 1가지를 반드시 포함할 것.
"""

        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.5),
            )
            return response.text.strip()
        except Exception:
            if wrong_categories:
                return (
                    f"{username}님, {difficulty} 난이도 퀴즈에서 정답률 {summary.get('accuracy', 0.0)}%를 기록하셨습니다. "
                    f"다음에는 특히 '{weak_text}' 유형을 중심으로 복습해 보시면 실력이 빠르게 향상될 거예요."
                )
            return (
                f"{username}님, {difficulty} 난이도 퀴즈에서 정답률 {summary.get('accuracy', 0.0)}%를 기록하셨습니다. "
                "전반적으로 안정적인 실력이니 다음 단계 난이도에도 도전해 보세요!"
            )