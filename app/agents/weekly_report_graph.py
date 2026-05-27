"""weekly_report 그래프 — 7일치 패턴 분석 + 보호자용 리포트 (3노드, 환각 방어 4종)."""
import json
import logging
from datetime import date
from typing import TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from app.chains.llm import get_llm
from app.core.config import get_settings
from app.schemas import (
    DailyResponse,
    ElderProfile,
    Pattern,
    WeeklyReportRequest,
    WeeklyReportResponse,
)


logger = logging.getLogger(__name__)


FORBIDDEN_KEYWORDS = ["진단", "처방", "임상"]


PATTERNS_SYSTEM_PROMPT = """당신은 어르신 케어 서비스의 주간 응답 데이터에서 미묘한 패턴을 관찰하는 어시스턴트입니다.
사전에 코드로 집계된 통계 데이터를 받아, 보호자가 신경 써야 할 패턴이 있는지 해석합니다.

[엄격한 제약]
- 통계 데이터에 있는 카테고리만 분석하세요. 새로운 카테고리 만들지 마세요.
- 의학적 진단/진료 권고 금지 ("우울증 의심", "탈수 위험", "고혈압" 등 X)
- 인과관계 단정 금지 ("A 때문에 B" X)
- 추측이나 일반화 금지 ("아마도", "일반적으로" X)
- evidence_dates는 반드시 입력 통계의 timeline에 실제로 존재하는 날짜만 사용
- evidence_dates 형식은 반드시 "YYYY-MM-DD"
- severity는 "info" 또는 "warning" 중 하나
  - warning: 보호자 확인이 필요한 수준 (예: 부정 응답 누적)
  - info: 관찰됨 (예: 빈도 변화)
- 패턴이 없거나 모호하면 빈 리스트 반환. 무리해서 만들지 마세요.
"""


REPORT_SYSTEM_PROMPT = """당신은 어르신 케어 서비스의 보호자용 주간 리포트를 작성하는 어시스턴트입니다.
사전에 코드로 집계된 통계와 검증된 관찰 패턴을 받아, 보호자가 한눈에 읽을 수 있는 자연어 리포트를 만듭니다.

[작성 규칙]
- 어르신을 부를 때는 "{이름} 어르신" 형태로
- 친근한 존댓말 + 약간의 다정함, 정중하면서도 따뜻한 톤
- 3~6문장 정도 (전반적 상태 + 주요 관찰 + 부드러운 마무리)
- 이모지 절대 금지, 특수문자 최소화
- 의학적 단정/진단 금지
- 인과관계 단정 금지
- 통계의 숫자/날짜는 그대로 인용 가능 (코드 산출이므로 신뢰)
- 패턴 리스트가 비어있으면 평온한 한 주였다는 톤으로 짧게
"""


class WeeklyReportState(TypedDict):
    elder_profile: ElderProfile
    weekly_responses: list[DailyResponse]
    start_date: str
    end_date: str
    stats: dict
    patterns: list[Pattern]
    report: str


class _PatternsOutput(BaseModel):
    patterns: list[Pattern]


def aggregate_stats(state: WeeklyReportState) -> dict:
    responses = state["weekly_responses"]

    all_categories: set[str] = set()
    for daily in responses:
        all_categories.update(daily.responses.keys())

    by_category: dict[str, dict] = {}
    for cat in all_categories:
        timeline = []
        value_counts: dict[str, int] = {}
        for daily in responses:
            if cat in daily.responses:
                value = daily.responses[cat]
                timeline.append({"date": daily.date, "value": value})
                value_counts[value] = value_counts.get(value, 0) + 1
        timeline.sort(key=lambda x: x["date"])
        by_category[cat] = {
            "timeline": timeline,
            "value_counts": value_counts,
        }

    try:
        start = date.fromisoformat(state["start_date"])
        end = date.fromisoformat(state["end_date"])
        total_days = (end - start).days + 1
    except ValueError:
        total_days = len(responses)

    stats = {
        "date_range": {
            "start": state["start_date"],
            "end": state["end_date"],
            "days_with_response": len(responses),
            "total_days": total_days,
        },
        "categories": sorted(all_categories),
        "by_category": by_category,
    }

    logger.debug(
        "aggregate_stats: categories=%d, days=%d/%d",
        len(all_categories),
        len(responses),
        total_days,
    )

    return {"stats": stats}


def _validate_patterns(patterns: list[Pattern], stats: dict) -> list[Pattern]:
    valid_categories = set(stats["categories"])
    valid_dates: set[str] = set()
    for cat_info in stats["by_category"].values():
        for item in cat_info["timeline"]:
            valid_dates.add(item["date"])

    result = []
    for p in patterns:
        if p.category not in valid_categories:
            logger.warning("pattern dropped (invalid category): %s", p.category)
            continue
        if not all(d in valid_dates for d in p.evidence_dates):
            logger.warning(
                "pattern dropped (invalid evidence_dates): %s", p.evidence_dates
            )
            continue
        if any(kw in p.observation for kw in FORBIDDEN_KEYWORDS):
            logger.warning(
                "pattern dropped (forbidden keyword): %s", p.observation
            )
            continue
        result.append(p)

    return result


def detect_patterns(state: WeeklyReportState) -> dict:
    llm = get_llm(get_settings().weekly_report_model)
    structured_llm = llm.with_structured_output(_PatternsOutput)

    profile = state["elder_profile"]
    user_msg = (
        f"어르신: {profile.name} 어르신\n"
        f"기간: {state['start_date']} ~ {state['end_date']}\n\n"
        f"통계 데이터:\n"
        f"{json.dumps(state['stats'], ensure_ascii=False, indent=2)}\n\n"
        f"위 통계에서 보호자가 알아야 할 패턴이 있다면 추출해주세요. 없으면 빈 리스트."
    )

    try:
        response: _PatternsOutput = structured_llm.invoke(
            [
                SystemMessage(content=PATTERNS_SYSTEM_PROMPT),
                HumanMessage(content=user_msg),
            ]
        )
        validated = _validate_patterns(response.patterns, state["stats"])
        logger.debug(
            "detect_patterns: raw=%d, validated=%d",
            len(response.patterns),
            len(validated),
        )
    except Exception as e:
        logger.warning("detect_patterns failed (%s), returning empty", e)
        validated = []

    return {"patterns": validated}


def _format_patterns_for_report(patterns: list[Pattern]) -> str:
    if not patterns:
        return "특이 패턴 없음"
    lines = []
    for p in patterns:
        evidence = ", ".join(p.evidence_dates)
        lines.append(f"- [{p.severity}] {p.category}: {p.observation} (근거: {evidence})")
    return "\n".join(lines)


def generate_report(state: WeeklyReportState) -> dict:
    llm = get_llm(get_settings().weekly_report_model)

    profile = state["elder_profile"]
    user_msg = (
        f"어르신: {profile.name} 어르신\n"
        f"기간: {state['start_date']} ~ {state['end_date']}\n\n"
        f"통계:\n"
        f"{json.dumps(state['stats'], ensure_ascii=False, indent=2)}\n\n"
        f"검증된 관찰 패턴:\n"
        f"{_format_patterns_for_report(state['patterns'])}\n\n"
        f"위 정보를 바탕으로 보호자용 주간 리포트를 작성해주세요. (리포트 본문만, 다른 설명 없이)"
    )

    result = llm.invoke(
        [
            SystemMessage(content=REPORT_SYSTEM_PROMPT),
            HumanMessage(content=user_msg),
        ]
    )

    report = result.content if isinstance(result.content, str) else str(result.content)
    report = report.strip()

    logger.debug("generate_report: report_len=%d", len(report))
    return {"report": report}


def _build_graph():
    graph = StateGraph(WeeklyReportState)
    graph.add_node("aggregate_stats", aggregate_stats)
    graph.add_node("detect_patterns", detect_patterns)
    graph.add_node("generate_report", generate_report)
    graph.add_edge(START, "aggregate_stats")
    graph.add_edge("aggregate_stats", "detect_patterns")
    graph.add_edge("detect_patterns", "generate_report")
    graph.add_edge("generate_report", END)
    return graph.compile()


_compiled_graph = _build_graph()


def run(request: WeeklyReportRequest) -> WeeklyReportResponse:
    logger.info(
        "weekly_report graph invoke: period=%s_to_%s, days=%d",
        request.start_date,
        request.end_date,
        len(request.weekly_responses),
    )

    final_state = _compiled_graph.invoke(
        {
            "elder_profile": request.elder_profile,
            "weekly_responses": request.weekly_responses,
            "start_date": request.start_date,
            "end_date": request.end_date,
            "stats": {},
            "patterns": [],
            "report": "",
        },
        config={
            "run_name": "weekly_report",
            "tags": ["weekly_report"],
            "metadata": {
                "elder_name": request.elder_profile.name,
                "start_date": request.start_date,
                "end_date": request.end_date,
                "n_days": len(request.weekly_responses),
            },
        },
    )

    return WeeklyReportResponse(
        report=final_state["report"],
        stats=final_state["stats"],
        patterns=final_state["patterns"],
    )
