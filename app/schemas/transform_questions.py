"""POST /transform-questions — 어르신용 질문 일괄 변환 입출력 스키마."""
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import DailyResponse, ElderProfile, ResponseType


MAX_QUESTIONS_PER_REQUEST = 20


class QuestionItem(BaseModel):
    """변환할 원본 질문 1개."""

    key: str = Field(
        min_length=1,
        description=(
            "질문 식별자. **Spring이 자유롭게 부여**하는 값 (enum 아님). "
            "응답에 그대로 echo되며, 같은 요청 내 중복 불가."
        ),
        examples=["meal"],
    )
    original: str = Field(
        min_length=1,
        description="변환 전 원본 질문 텍스트 (Spring 체크리스트 템플릿).",
        examples=["오늘 식사 하셨나요?"],
    )
    response_type: ResponseType = Field(
        description=(
            "응답 UI 타입. AI는 이 타입에 맞춰 발화 형식을 조정함.\n"
            "- `yes_no`: 네/아니요 (닫힌 형)\n"
            "- `three_step`: 3단계 (괜찮아요/조금 불편/많이 힘듦)\n"
            "- `multi_select`: 다중 선택\n"
            "- `emoji`: 이모지 선택\n"
            "- `text`: 자유 응답"
        ),
        examples=["yes_no"],
    )


class TransformedQuestionItem(BaseModel):
    """변환된 질문 1개. 요청 QuestionItem과 1:1 매칭."""

    key: str = Field(description="요청의 key 그대로 echo.", examples=["meal"])
    original: str = Field(
        description="요청의 original 그대로 echo.",
        examples=["오늘 식사 하셨나요?"],
    )
    transformed: str = Field(
        description="어르신용으로 변환된 질문 텍스트 (1~3문장, 이모지 없음).",
        examples=["김순자 어르신, 오늘 아침은 잘 챙겨 드셨어요?"],
    )
    response_type: ResponseType = Field(
        description="요청의 response_type 그대로 echo.",
        examples=["yes_no"],
    )
    audio_url: str | None = Field(
        default=None,
        description=(
            "변환된 텍스트의 TTS(mp3) S3 URL. 버킷 public 정책에 의해 "
            "서명 없이 직접 접근 가능. TTS 또는 S3 업로드 실패 시 `null` "
            "(텍스트는 정상 반환). 어르신 음성 재생 시 사용."
        ),
        examples=[
            "https://ddiring-bucket.s3.ap-northeast-2.amazonaws.com/tts/465212f1-197f-4df1-8397-2aa3702c2548.mp3"
        ],
    )


class TransformQuestionsRequest(BaseModel):
    """질문 일괄 변환 요청."""

    elder_profile: ElderProfile = Field(description="어르신 정보.")
    recent_responses: list[DailyResponse] = Field(
        description="최근 응답 이력 (최근 3일 권장, 빈 배열 허용).",
    )
    questions: list[QuestionItem] = Field(
        min_length=1,
        max_length=MAX_QUESTIONS_PER_REQUEST,
        description=f"변환할 원본 질문 목록 (1~{MAX_QUESTIONS_PER_REQUEST}개, key unique).",
    )

    @model_validator(mode="after")
    def check_unique_keys(self):
        keys = [q.key for q in self.questions]
        if len(keys) != len(set(keys)):
            raise ValueError("questions[].key must be unique within a request")
        return self

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "elder_profile": {"name": "김순자"},
                    "recent_responses": [
                        {
                            "date": "2026-05-19",
                            "responses": {"식사": "예", "기분": "외로움"},
                        }
                    ],
                    "questions": [
                        {
                            "key": "meal",
                            "original": "오늘 식사 하셨나요?",
                            "response_type": "yes_no",
                        },
                        {
                            "key": "mood",
                            "original": "오늘 기분이 어떠세요?",
                            "response_type": "emoji",
                        },
                    ],
                }
            ]
        }
    )


class TransformQuestionsResponse(BaseModel):
    """질문 일괄 변환 응답."""

    transformed_questions: list[TransformedQuestionItem] = Field(
        description="변환 결과. 요청 questions[]와 순서·개수·key가 1:1 매칭.",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "transformed_questions": [
                        {
                            "key": "meal",
                            "original": "오늘 식사 하셨나요?",
                            "transformed": "김순자 어르신, 오늘 아침은 잘 챙겨 드셨어요?",
                            "response_type": "yes_no",
                            "audio_url": "https://ddiring-bucket.s3.ap-northeast-2.amazonaws.com/tts/465212f1-197f-4df1-8397-2aa3702c2548.mp3",
                        },
                        {
                            "key": "mood",
                            "original": "오늘 기분이 어떠세요?",
                            "transformed": "오늘은 마음이 좀 어떠세요?",
                            "response_type": "emoji",
                            "audio_url": "https://ddiring-bucket.s3.ap-northeast-2.amazonaws.com/tts/8f3a91d7-b8c2-4a12-9e35-1b7d2c5f8a91.mp3",
                        },
                    ]
                }
            ]
        }
    )
