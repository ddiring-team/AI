"""POST /transform-question — 어르신용 질문 변환 입출력 스키마."""
from pydantic import BaseModel

from app.schemas.common import DailyResponse, ElderProfile, ResponseType


class TransformQuestionRequest(BaseModel):
    elder_id: str
    session_id: str
    elder_profile: ElderProfile
    recent_responses: list[DailyResponse]
    original_question: str
    response_type: ResponseType


class TransformQuestionResponse(BaseModel):
    transformed_question: str
    response_type: ResponseType
