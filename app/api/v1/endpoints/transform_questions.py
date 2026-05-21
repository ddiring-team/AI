"""POST /ai/transform-questions — 어르신용 질문 일괄 변환."""
import logging

from fastapi import APIRouter

from app.agents.question_transform_graph import run as run_question_transform_graph
from app.schemas import TransformQuestionsRequest, TransformQuestionsResponse


logger = logging.getLogger(__name__)
router = APIRouter()


@router.post(
    "/transform-questions",
    response_model=TransformQuestionsResponse,
    summary="[어르신] 질문 텍스트 일괄 변환",
    description="어르신 케어 체크리스트의 원본 질문 목록을 어르신용 발화로 일괄 변환합니다.",
    responses={
        200: {"description": "성공"},
        422: {"description": "입력 검증 실패"},
        500: {"description": "서버 오류"},
    },
)
def transform_questions(request: TransformQuestionsRequest) -> TransformQuestionsResponse:
    logger.info(
        "transform_questions called: n_questions=%d",
        len(request.questions),
    )
    return run_question_transform_graph(request)
