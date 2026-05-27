"""daily_summary 그래프 — 보호자용 일일 종합 요약 (stateless 단일 노드)."""
import logging
from typing import TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from app.chains.llm import get_llm
from app.core.config import get_settings
from app.schemas import (
    DailyResponse,
    DailySummaryRequest,
    DailySummaryResponse,
    ElderProfile,
)


logger = logging.getLogger(__name__)


SYSTEM_PROMPT = """당신은 어르신 케어 서비스의 보호자용 일일 요약을 작성하는 어시스턴트입니다.
어르신의 그날 체크리스트 응답을 종합해, 보호자가 한눈에 파악할 수 있는 요약과 핵심 포인트를 만듭니다.

[summary 작성 규칙]
- 어르신을 부를 때는 "{이름} 어르신" 형태로
- 친근한 존댓말 + 약간의 다정함
- 2~3문장 이내 (그날의 전반적 상태 설명)
- 이모지 절대 금지, 특수문자 최소화
- 의학적 단정/진단 금지 (예: "탈수 위험", "우울증 의심" 등 X)
- 인과관계 단정 금지
- 패턴 분석/추세 추정 금지 (이건 주간 리포트가 담당)

[highlights 작성 규칙]
- 핵심 관찰 포인트 1줄짜리 키워드 리스트 (UI 칩/뱃지 표시용)
- 3~5개 권장 (특이사항 없으면 더 적어도 됨)
- 짧고 명확하게 (예: "식사량 감소", "약 복용 정상", "기분 저조")
- 응답이 매우 적은 날은 빈 리스트도 허용
"""


class DailySummaryState(TypedDict):
    elder_profile: ElderProfile
    daily_response: DailyResponse
    summary: str
    highlights: list[str]


def _build_user_message(state: DailySummaryState) -> str:
    profile = state["elder_profile"]
    daily = state["daily_response"]
    if daily.responses:
        responses_text = "\n".join(
            f"- {category}: {answer}" for category, answer in daily.responses.items()
        )
    else:
        responses_text = "- 응답 없음"
    return (
        f"어르신 정보:\n"
        f"- 이름: {profile.name}\n\n"
        f"날짜: {daily.date}\n\n"
        f"오늘 응답:\n"
        f"{responses_text}\n\n"
        f"위 응답을 바탕으로 보호자용 일일 요약과 highlights를 작성해주세요."
    )


def summarize(state: DailySummaryState) -> dict:
    llm = get_llm(get_settings().daily_summary_model)
    structured_llm = llm.with_structured_output(DailySummaryResponse)

    response: DailySummaryResponse = structured_llm.invoke(
        [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=_build_user_message(state)),
        ]
    )

    logger.debug(
        "daily_summary LLM result: summary_len=%d, highlights_count=%d",
        len(response.summary),
        len(response.highlights),
    )

    return {
        "summary": response.summary,
        "highlights": response.highlights,
    }


def _build_graph():
    graph = StateGraph(DailySummaryState)
    graph.add_node("summarize", summarize)
    graph.add_edge(START, "summarize")
    graph.add_edge("summarize", END)
    return graph.compile()


_compiled_graph = _build_graph()


def run(request: DailySummaryRequest) -> DailySummaryResponse:
    logger.info(
        "daily_summary graph invoke: date=%s",
        request.daily_response.date,
    )

    final_state = _compiled_graph.invoke(
        {
            "elder_profile": request.elder_profile,
            "daily_response": request.daily_response,
            "summary": "",
            "highlights": [],
        },
        config={
            "run_name": "daily_summary",
            "tags": ["daily_summary"],
            "metadata": {
                "elder_name": request.elder_profile.name,
                "date": request.daily_response.date,
                "n_responses": len(request.daily_response.responses),
            },
        },
    )

    return DailySummaryResponse(
        summary=final_state["summary"],
        highlights=final_state["highlights"],
    )
