"""risk_message 그래프 — 보호자용 위험 알림 문구 생성 (stateless 단일 노드)."""
import json
import logging
from typing import TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from app.chains.llm import get_llm
from app.core.config import get_settings
from app.schemas import (
    ElderProfile,
    RiskInfo,
    RiskMessageRequest,
    RiskMessageResponse,
    Severity,
)


logger = logging.getLogger(__name__)


SYSTEM_PROMPT = """당신은 어르신 케어 서비스의 보호자용 알림을 작성하는 어시스턴트입니다.
Spring 백엔드가 룰로 감지한 위험 정보를 받아, 보호자에게 전달할 따뜻한 한국어 알림 문구를 만듭니다.

[작성 규칙]
- 어르신을 부를 때는 "{이름} 어르신" 형태로
- 친근한 존댓말 + 약간의 다정함, 정중하면서도 따뜻한 톤
- 1~2문장 이내 (상태 설명 + 부드러운 권유)
- 이모지 절대 금지, 특수문자 최소화
- 의학적 단정/진단 금지 (예: "탈수 위험" 같은 진단 표현 X)
- 인과관계 단정 금지

[severity 결정 가이드]
- "warning": 보호자가 직접 확인이 필요한 수준 (예: 즉시 위험, 연속 N일 누락 등)
- "info": 관찰됨, 즉각 대응 불필요 (예: 빈도 다소 증가 등)
"""


class RiskMessageState(TypedDict):
    elder_profile: ElderProfile
    risk_info: RiskInfo
    message: str
    severity: Severity


def _build_user_message(state: RiskMessageState) -> str:
    profile = state["elder_profile"]
    risk = state["risk_info"]
    details_text = json.dumps(risk.details, ensure_ascii=False, indent=2)
    return (
        f"어르신 정보:\n"
        f"- 이름: {profile.name}\n\n"
        f"감지된 위험:\n"
        f"- 종류: {risk.type}\n"
        f"- 카테고리: {risk.category}\n"
        f"- 세부 정보: {details_text}\n\n"
        f"위 정보를 바탕으로 보호자용 알림을 작성해주세요."
    )


def generate_message(state: RiskMessageState) -> dict:
    llm = get_llm(get_settings().risk_message_model)
    structured_llm = llm.with_structured_output(RiskMessageResponse)

    response: RiskMessageResponse = structured_llm.invoke(
        [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=_build_user_message(state)),
        ]
    )

    logger.debug(
        "risk_message LLM result: severity=%s, message_len=%d",
        response.severity,
        len(response.message),
    )

    return {
        "message": response.message,
        "severity": response.severity,
    }


def _build_graph():
    graph = StateGraph(RiskMessageState)
    graph.add_node("generate_message", generate_message)
    graph.add_edge(START, "generate_message")
    graph.add_edge("generate_message", END)
    return graph.compile()


_compiled_graph = _build_graph()


def run(request: RiskMessageRequest) -> RiskMessageResponse:
    logger.info(
        "risk_message graph invoke: category=%s, type=%s",
        request.risk_info.category,
        request.risk_info.type,
    )

    final_state = _compiled_graph.invoke(
        {
            "elder_profile": request.elder_profile,
            "risk_info": request.risk_info,
            "message": "",
            "severity": "info",
        },
        config={
            "run_name": "risk_message",
            "tags": ["risk_message"],
            "metadata": {
                "elder_name": request.elder_profile.name,
                "risk_category": request.risk_info.category,
                "risk_type": request.risk_info.type,
            },
        },
    )

    return RiskMessageResponse(
        message=final_state["message"],
        severity=final_state["severity"],
    )
