"""question_transform 그래프 — 어르신용 질문 변환 (SQLite checkpointer + fallback)."""
import logging
import sqlite3
from pathlib import Path
from typing import TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from app.chains.llm import get_llm
from app.core.config import get_settings
from app.schemas import (
    DailyResponse,
    ElderProfile,
    ResponseType,
    TransformQuestionRequest,
    TransformQuestionResponse,
)


logger = logging.getLogger(__name__)

MAX_HISTORY_FOR_PROMPT = 5


SYSTEM_PROMPT = """당신은 어르신 케어 서비스에서, 매일 받는 체크리스트 질문을 어르신께 따뜻하게 전달할 수 있도록 변환하는 어시스턴트입니다.

[톤 규칙]
- 어르신을 부를 때는 "{이름} 어르신" 형태로
- 친근한 존댓말 + 약간의 다정함, 정중하면서도 따뜻한 톤
- 1~3문장 자동 조절:
  - 짧게(1문장): 단순 체크 질문
  - 적당히(1~2문장): 호칭 부르고 일반 질문
  - 길게(2~3문장): 맥락 참조 또는 안부 살피기
- 이모지 절대 금지
- 특수문자 최소화, 자연스러운 끊어 읽기 가능한 문장 구조
- 의학적 단정/진단 금지
- 인과관계 단정 금지

[응답 타입별 발화 형식]
- yes_no: 네/아니요로 답하기 좋게 닫힌 형태
- three_step: 정도를 묻는 열린 형태 ("어떠세요?")
- multi_select: "어떤 것"을 묻는 선택형
- emoji: 기분/감정을 부드럽게 묻기
- text: 자유 응답을 유도, 편안하게 말씀하시도록

[맥락 활용]
- 최근 3일 응답이 있으면 자연스럽게 참조 (단, 직접 인용 금지)
- 최근 응답 데이터가 없으면 일반 안부로
- 같은 세션 안에서 직전 변환과 너무 비슷한 표현 반복 자제
"""


class QuestionTransformState(TypedDict):
    elder_profile: ElderProfile
    recent_responses: list[DailyResponse]
    original_question: str
    response_type: ResponseType
    session_history: list[dict]
    transformed_question: str


def _format_recent_responses(responses: list[DailyResponse]) -> str:
    if not responses:
        return "데이터 없음"
    lines = []
    for daily in responses:
        items = ", ".join(f"{k}: {v}" for k, v in daily.responses.items())
        lines.append(f"- {daily.date}: {items}")
    return "\n".join(lines)


def _format_session_history(history: list[dict]) -> str:
    if not history:
        return "이번이 첫 질문입니다."
    recent = history[-MAX_HISTORY_FOR_PROMPT:]
    lines = []
    for entry in recent:
        lines.append(f"- 원본: {entry['original']}")
        lines.append(f"  변환: {entry['transformed']}")
    return "\n".join(lines)


def _build_user_message(state: QuestionTransformState) -> str:
    profile = state["elder_profile"]
    return (
        f"어르신 정보:\n"
        f"- 이름: {profile.name}\n\n"
        f"최근 3일 응답:\n"
        f"{_format_recent_responses(state['recent_responses'])}\n\n"
        f"이번 세션의 직전 변환 (최근 {MAX_HISTORY_FOR_PROMPT}개):\n"
        f"{_format_session_history(state.get('session_history') or [])}\n\n"
        f"응답 타입: {state['response_type']}\n\n"
        f"원본 질문: {state['original_question']}\n\n"
        f"위 정보를 바탕으로 어르신용 따뜻한 질문 텍스트를 한 줄로 출력해주세요. "
        f"(변환된 질문만, 다른 설명 없이)"
    )


def transform(state: QuestionTransformState) -> dict:
    history = state.get("session_history") or []

    llm = get_llm(get_settings().question_transform_model)
    result = llm.invoke(
        [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=_build_user_message(state)),
        ]
    )

    transformed = result.content if isinstance(result.content, str) else str(result.content)
    transformed = transformed.strip()

    new_history = history + [
        {"original": state["original_question"], "transformed": transformed}
    ]

    logger.debug(
        "question_transform LLM result: len=%d, history_size=%d",
        len(transformed),
        len(new_history),
    )

    return {
        "transformed_question": transformed,
        "session_history": new_history,
    }


def _build_graph(checkpointer=None):
    graph = StateGraph(QuestionTransformState)
    graph.add_node("transform", transform)
    graph.add_edge(START, "transform")
    graph.add_edge("transform", END)
    if checkpointer is not None:
        return graph.compile(checkpointer=checkpointer)
    return graph.compile()


def _build_checkpointer() -> SqliteSaver:
    db_path = get_settings().sqlite_path
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    saver = SqliteSaver(conn)
    saver.setup()
    return saver


try:
    _checkpointer = _build_checkpointer()
    _checkpointed_graph = _build_graph(_checkpointer)
    logger.info(
        "question_transform: SQLite checkpointer initialized at %s",
        get_settings().sqlite_path,
    )
except Exception as e:
    logger.warning(
        "question_transform: checkpointer init failed (%s), persistence disabled", e
    )
    _checkpointed_graph = None

_fallback_graph = _build_graph(None)


def run(request: TransformQuestionRequest) -> TransformQuestionResponse:
    logger.info(
        "question_transform graph invoke: elder_id=%s, session_id=%s",
        request.elder_id,
        request.session_id,
    )

    state_input = {
        "elder_profile": request.elder_profile,
        "recent_responses": request.recent_responses,
        "original_question": request.original_question,
        "response_type": request.response_type,
    }

    if _checkpointed_graph is not None:
        try:
            config = {"configurable": {"thread_id": request.session_id}}
            final = _checkpointed_graph.invoke(state_input, config)
        except sqlite3.Error as e:
            logger.warning(
                "SQLite error during invoke (%s), falling back to no-checkpointer", e
            )
            final = _fallback_graph.invoke(state_input)
    else:
        final = _fallback_graph.invoke(state_input)

    return TransformQuestionResponse(
        transformed_question=final["transformed_question"],
        response_type=request.response_type,
    )
