"""POST /transform-questions — 어르신용 질문 일괄 변환 입출력 스키마."""
from pydantic import BaseModel, Field, model_validator

from app.schemas.common import DailyResponse, ElderProfile, ResponseType


MAX_QUESTIONS_PER_REQUEST = 20


class QuestionItem(BaseModel):
    key: str = Field(min_length=1)
    original: str = Field(min_length=1)
    response_type: ResponseType


class TransformedQuestionItem(BaseModel):
    key: str
    original: str
    transformed: str
    response_type: ResponseType


class TransformQuestionsRequest(BaseModel):
    elder_profile: ElderProfile
    recent_responses: list[DailyResponse]
    questions: list[QuestionItem] = Field(min_length=1, max_length=MAX_QUESTIONS_PER_REQUEST)

    @model_validator(mode="after")
    def check_unique_keys(self):
        keys = [q.key for q in self.questions]
        if len(keys) != len(set(keys)):
            raise ValueError("questions[].key must be unique within a request")
        return self


class TransformQuestionsResponse(BaseModel):
    transformed_questions: list[TransformedQuestionItem]
