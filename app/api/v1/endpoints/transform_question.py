"""POST /ai/transform-question — 어르신용 질문 변환 (dummy 응답)."""
import logging

from fastapi import APIRouter

from app.schemas import TransformQuestionRequest, TransformQuestionResponse


logger = logging.getLogger(__name__)
router = APIRouter()


@router.post(
    "/transform-question",
    response_model=TransformQuestionResponse,
    summary="[어르신] 질문 텍스트 변환",
    description="원본 체크리스트 질문을 어르신 프로필/최근 응답을 바탕으로 따뜻한 발화로 변환합니다.",
)
def transform_question(request: TransformQuestionRequest) -> TransformQuestionResponse:
    """TODO: LangGraph 질문 변환 그래프 연결."""
    logger.info(
        "transform_question called: elder_id=%s, session_id=%s",
        request.elder_id,
        request.session_id,
    )
    return TransformQuestionResponse(
        transformed_question=request.original_question,
        response_type=request.response_type,
    )
