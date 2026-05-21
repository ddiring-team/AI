"""POST /ai/weekly-report — 7일치 패턴 분석 + 보호자용 리포트."""
import logging

from fastapi import APIRouter

from app.agents.weekly_report_graph import run as run_weekly_report_graph
from app.schemas import WeeklyReportRequest, WeeklyReportResponse


logger = logging.getLogger(__name__)
router = APIRouter()


@router.post(
    "/weekly-report",
    response_model=WeeklyReportResponse,
    summary="[보호자 분석] 주간 패턴 리포트",
    description=(
        "어르신의 한 주치 응답을 통계·패턴·자연어 리포트로 종합합니다.\n\n"
        "**호출 흐름**\n"
        "```\n"
        "매주 일요일 23:00 또는 보호자 요청      (spring)\n"
        "       ↓\n"
        "   최근 7일치 응답 조회                 (spring)\n"
        "       ↓\n"
        "  ★ 이 API 호출 ★                       (spring → fastapi)\n"
        "       ↓\n"
        "   리포트 + 통계 + 패턴 반환            (fastapi → spring)\n"
        "       ↓\n"
        "보호자 앱에 표시                        (spring → front)\n"
        "```"
    ),
    responses={
        200: {"description": "성공 (패턴 0개도 정상)"},
        422: {"description": "입력 검증 실패 (date 포맷, start_date > end_date 등)"},
        500: {"description": "서버 오류"},
    },
)
def weekly_report(request: WeeklyReportRequest) -> WeeklyReportResponse:
    logger.info(
        "weekly_report called: period=%s_to_%s",
        request.start_date,
        request.end_date,
    )
    return run_weekly_report_graph(request)
