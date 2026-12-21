from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class Record(BaseModel):
    record_id: Optional[int] = None
    username: str = Field(..., min_length=2, description="사용자 닉네임")
    difficulty: str = Field(..., description="퀴즈 난이도")
    total_score: int = Field(..., ge=0, description="최종 점수 (기본 + 스피드 보너스)")
    correct_count: int = Field(..., ge=0, description="정답 수")
    wrong_count: int = Field(..., ge=0, description="오답 수")
    average_time: float = Field(default=0.0, ge=0.0, description="문제당 평균 풀이 시간(초)")
    created_at: Optional[datetime] = None