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
    description=(
        "오늘의 체크리스트 원본 질문 목록을 한 번에 받아, "
        "어르신 프로필/최근 응답을 바탕으로 따뜻한 발화로 일괄 변환합니다. "
        "stateless — 동일 입력이라도 결과는 호출마다 달라질 수 있으므로 Spring 측 캐싱을 권장합니다."
    ),
)
def transform_questions(request: TransformQuestionsRequest) -> TransformQuestionsResponse:
    logger.info(
        "transform_questions called: n_questions=%d",
        len(request.questions),
    )
    return run_question_transform_graph(request)
