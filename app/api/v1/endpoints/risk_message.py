"""POST /ai/risk-message — 보호자용 위험 알림 문구 (dummy 응답)."""
import logging

from fastapi import APIRouter

from app.schemas import RiskMessageRequest, RiskMessageResponse


logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/risk-message", response_model=RiskMessageResponse)
def risk_message(request: RiskMessageRequest) -> RiskMessageResponse:
    """TODO: LangGraph 알림 문구 그래프 연결."""
    logger.info(
        "risk_message called: category=%s, type=%s",
        request.risk_info.category,
        request.risk_info.type,
    )
    return RiskMessageResponse(
        message=f"[dummy] {request.risk_info.category} 관련 알림",
        severity="info",
    )
