"""POST /ai/risk-message — 보호자용 위험 알림 문구 생성."""
import logging

from fastapi import APIRouter

from app.agents.risk_message_graph import run as run_risk_message_graph
from app.schemas import RiskMessageRequest, RiskMessageResponse


logger = logging.getLogger(__name__)
router = APIRouter()


@router.post(
    "/risk-message",
    response_model=RiskMessageResponse,
    summary="[보호자 분석] 위험 알림 문구 생성",
    description=(
        "Spring이 감지한 위험 정보를 받아 보호자용 알림 문구로 변환합니다.\n\n"
        "**호출 흐름**\n"
        "```\n"
        "어르신 응답 입력                        (front)\n"
        "       ↓\n"
        "   위험 감지                            (spring)\n"
        "       ↓\n"
        "  ★ 이 API 호출 ★                       (spring → fastapi)\n"
        "       ↓\n"
        "   알림 문구 반환                       (fastapi → spring)\n"
        "       ↓\n"
        "보호자에게 알림 발송                    (spring → front)\n"
        "```"
    ),
    responses={
        200: {"description": "성공"},
        422: {"description": "입력 검증 실패"},
        500: {"description": "서버 오류"},
    },
)
def risk_message(request: RiskMessageRequest) -> RiskMessageResponse:
    logger.info(
        "risk_message called: category=%s, type=%s",
        request.risk_info.category,
        request.risk_info.type,
    )
    return run_risk_message_graph(request)
