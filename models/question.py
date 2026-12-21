from typing import List, Literal, Optional
from pydantic import BaseModel, Field

CategoryType = Literal["맞춤법", "띄어쓰기", "표준어", "외래어"]
DifficultyType = Literal["초급", "중급", "고급", "마스터"]
SourceType = Literal["ai", "preset"]
GenerationType = Literal["신규", "유사", "취약점"]


class Question(BaseModel):
    question_id: Optional[int] = None
    question_text: str = Field(..., min_length=5, description="문제 내용")
    options: List[str] = Field(..., min_length=4, max_length=4, description="4지선다 선택지")
    answer: str = Field(..., description="정답 텍스트 (options 중 하나)")
    explanation: str = Field(..., min_length=5, description="정답 해설")
    category: CategoryType = Field(default="맞춤법", description="문제 유형")
    difficulty: DifficultyType = Field(default="중급", description="난이도")
    example_sentence: str = Field(default="", description="올바른 예문")
    rule_summary: str = Field(default="", description="관련 맞춤법 규칙 요약")
    source_type: SourceType = Field(default="ai", description="출처 (ai/preset)")
    generation_type: GenerationType = Field(default="신규", description="생성 유형 (신규/유사/취약점)")
    reference_question_id: Optional[int] = Field(default=None, description="참고한 기존 문제 ID")
    rule_id: Optional[str] = Field(default=None, description="적용된 맞춤법 규칙 ID (예: SP-001)")