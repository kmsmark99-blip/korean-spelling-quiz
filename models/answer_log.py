from typing import Optional
from pydantic import BaseModel, Field


class AnswerLog(BaseModel):
    log_id: Optional[int] = None
    record_id: int = Field(..., description="퀴즈 기록 ID")
    question_id: int = Field(..., description="문제 ID")
    selected_answer: str = Field(default="", description="사용자가 선택한 답")
    is_correct: bool = Field(..., description="정답 여부")
    category: str = Field(default="맞춤법", description="문제 유형")
    time_taken: float = Field(default=0.0, ge=0.0, description="풀이 시간(초)")
    is_timeout: bool = Field(default=False, description="시간 초과 여부")