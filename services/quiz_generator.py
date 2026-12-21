import json
import re
import time
from pathlib import Path
from typing import List, Optional

from google import genai
from google.genai import types

from models.question import Question


class QuizGenerator:
    def __init__(self, api_key: str, model_name: str = "gemini-3.5-flash-lite"):
        self.client = genai.Client(api_key=api_key)
        self.model_name = model_name
        self.rules = self._load_rules("data/korean_rules.json")

    def _load_rules(self, path_str: str) -> List[dict]:
        path = Path(path_str)
        if not path.exists():
            return []
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _filter_rules(
        self, difficulty: str, category: Optional[str]
    ) -> List[dict]:
        filtered = (
            [r for r in self.rules if r.get("category") == category]
            if category
            else self.rules
        )
        diff_matched = [r for r in filtered if r.get("difficulty") == difficulty]
        return diff_matched if diff_matched else filtered

    def _build_prompt(
        self,
        num_questions: int,
        difficulty: str,
        category: Optional[str] = None,
        generation_type: str = "신규",
        existing_questions: Optional[List[str]] = None,
    ) -> str:
        selected_rules = self._filter_rules(difficulty, category)
        rules_text = json.dumps(selected_rules[:10], ensure_ascii=False, indent=2)
        cat_label = category if category else "맞춤법, 띄어쓰기, 표준어, 외래어"
        dup_text = (
            "\n".join(f"- {q}" for q in existing_questions[-10:])
            if existing_questions
            else "없음"
        )

        return f"""당신은 한국어 어문 규정 전문가입니다.
아래 조건에 맞는 4지선다형 퀴즈 문제를 정확히 {num_questions}개 생성해 주세요.

[출제 조건]
- 난이도: {difficulty}
- 분야(category): {cat_label}
- 출제 유형(generation_type): {generation_type}
- 참고 어문 규정 데이터:
{rules_text}

[중복 방지 — 아래 기존 문제와 겹치지 않게 출제]
{dup_text}

[출력 형식 — 반드시 순수 JSON 배열로만 응답]
[
  {{
    "question_text": "문제 지문",
    "options": ["보기1", "보기2", "보기3", "보기4"],
    "answer": "보기 중 정답과 완전히 동일한 문자열",
    "explanation": "정답 이유와 어문 규정 해설",
    "category": "{category or '맞춤법'}",
    "difficulty": "{difficulty}",
    "example_sentence": "정답이 쓰인 예문",
    "rule_summary": "핵심 규정 한 줄 요약",
    "rule_id": "참고 규정의 rule_id (없으면 null)"
  }}
]
"""

    def _extract_json(self, text: str) -> List[dict]:
        """응답 텍스트에서 JSON 배열만 안전하게 추출합니다."""
        cleaned = text.strip()
        code_block = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
        if code_block:
            cleaned = code_block.group(1).strip()

        start = cleaned.find("[")
        end = cleaned.rfind("]")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]

        data = json.loads(cleaned)
        return data if isinstance(data, list) else []

    def _call_gemini_with_retry(
        self, prompt: str, max_retries: int = 3
    ) -> str:
        """503 UNAVAILABLE 등 일시적 서버 오류 시 자동 재시도합니다."""
        last_error = None
        for attempt in range(max_retries):
            try:
                response = self.client.models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.7,
                        response_mime_type="application/json",
                    ),
                )
                if response and response.text:
                    return response.text
                raise ValueError("Gemini API로부터 빈 응답을 받았습니다.")
            except Exception as e:
                last_error = e
                err_msg = str(e)
                if ("503" in err_msg or "429" in err_msg) and attempt < max_retries - 1:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise last_error
        raise last_error

    def generate_questions(
        self,
        num_questions: Optional[int] = None,
        count: Optional[int] = None,
        difficulty: str = "초급",
        category: Optional[str] = None,
        generation_type: str = "신규",
        existing_questions: Optional[List[str]] = None,
        **kwargs,
    ) -> List[Question]:
        target_count = count if count is not None else (num_questions or 5)
        prompt = self._build_prompt(
            num_questions=target_count,
            difficulty=difficulty,
            category=category,
            generation_type=generation_type,
            existing_questions=existing_questions,
        )

        try:
            raw_text = self._call_gemini_with_retry(prompt, max_retries=3)
            raw_items = self._extract_json(raw_text)
        except Exception as e:
            print(f"[QuizGenerator] 문제 생성 에러: {repr(e)}")
            return []

        valid_questions: List[Question] = []
        for idx, item in enumerate(raw_items, start=1):
            if not isinstance(item, dict):
                continue

            options = item.get("options", [])
            answer = item.get("answer", "")
            # 자체 기본 검증 (보기 4개, 정답이 보기 안에 포함됨)
            if not isinstance(options, list) or len(options) != 4 or answer not in options:
                continue

            try:
                q = Question(
                    question_id=idx,
                    question_text=item.get("question_text", ""),
                    options=options,
                    answer=answer,
                    explanation=item.get("explanation", ""),
                    category=item.get("category", category or "맞춤법"),
                    difficulty=item.get("difficulty", difficulty),
                    example_sentence=item.get("example_sentence", ""),
                    rule_summary=item.get("rule_summary", ""),
                    rule_id=item.get("rule_id"),
                )
                valid_questions.append(q)
            except Exception as e:
                print(f"[QuizGenerator] Question 변환 실패({idx}): {repr(e)}")
                continue

        return valid_questions[:target_count]