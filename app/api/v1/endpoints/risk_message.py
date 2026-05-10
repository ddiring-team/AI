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
    description="보호자 분석 용 한 문장 알림 텍스트를 생성합니다.",
)
def risk_message(request: RiskMessageRequest) -> RiskMessageResponse:
    logger.info(
        "risk_message called: category=%s, type=%s",
        request.risk_info.category,
        request.risk_info.type,
    )
    return run_risk_message_graph(request)
