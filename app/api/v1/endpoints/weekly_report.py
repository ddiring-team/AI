"""POST /ai/weekly-report — 7일치 패턴 분석 + 보호자용 리포트 (dummy 응답)."""
import logging

from fastapi import APIRouter

from app.schemas import WeeklyReportRequest, WeeklyReportResponse


logger = logging.getLogger(__name__)
router = APIRouter()


@router.post(
    "/weekly-report",
    response_model=WeeklyReportResponse,
    summary="[보호자 분석] 주간 패턴 리포트",
    description="7일치 응답을 통계와 패턴으로 분석해 보호자용 주간 리포트를 생성합니다.",
)
def weekly_report(request: WeeklyReportRequest) -> WeeklyReportResponse:
    """TODO: LangGraph 주간 리포트 그래프 연결."""
    logger.info(
        "weekly_report called: period=%s_to_%s",
        request.start_date,
        request.end_date,
    )
    return WeeklyReportResponse(
        report="[dummy] 주간 리포트 미구현",
        stats={},
        patterns=[],
    )
