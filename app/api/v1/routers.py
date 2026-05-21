"""v1 API 집계 라우터.

각 endpoint 모듈의 router를 모아 단일 router로 export합니다.
main.py에서 prefix="/ai"로 include합니다.
"""
from fastapi import APIRouter

from app.api.v1.endpoints import (
    daily_summary,
    risk_message,
    transform_questions,
    weekly_report,
)


router = APIRouter(tags=["ai"])
router.include_router(transform_questions.router)
router.include_router(risk_message.router)
router.include_router(daily_summary.router)
router.include_router(weekly_report.router)
