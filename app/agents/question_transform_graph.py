"""question_transform 그래프 — 어르신용 질문 일괄 변환 + TTS.

흐름: START → transform (LLM) → tts (OpenAI TTS + S3) → END

transform 노드는 sync, tts 노드는 async (asyncio.gather로 N문항 병렬 처리).
LangGraph는 sync/async 노드 혼합 지원 — 그래프는 ainvoke로 호출.
"""
import asyncio
import logging
import uuid
from typing import TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langsmith import traceable
from pydantic import BaseModel, Field

from app.chains.llm import get_llm
from app.chains.openai_tts import synthesize
from app.chains.s3_client import public_url, upload_audio
from app.core.config import get_settings
from app.schemas import (
    DailyResponse,
    ElderProfile,
    QuestionItem,
    TransformedQuestionItem,
    TransformQuestionsRequest,
    TransformQuestionsResponse,
)


logger = logging.getLogger(__name__)


SYSTEM_PROMPT = """당신은 어르신 케어 서비스에서, 매일 받는 체크리스트 질문 목록을 어르신께 따뜻하게 전달할 수 있도록 일괄 변환하는 어시스턴트입니다.

[톤 규칙]
- 어르신을 부를 때는 "{이름} 어르신" 형태로
- 친근한 존댓말 + 약간의 다정함, 정중하면서도 따뜻한 톤
- 각 질문은 1~3문장 자동 조절:
  - 짧게(1문장): 단순 체크 질문
  - 적당히(1~2문장): 호칭 부르고 일반 질문
  - 길게(2~3문장): 맥락 참조 또는 안부 살피기
- 이모지 절대 금지
- 특수문자 최소화, 자연스러운 끊어 읽기 가능한 문장 구조
- 의학적 단정/진단 금지, 인과관계 단정 금지

[응답 타입별 발화 형식]
- yes_no: 네/아니요로 답하기 좋게 닫힌 형태
- three_step: 정도를 묻는 열린 형태 ("어떠세요?")
- multi_select: "어떤 것"을 묻는 선택형
- emoji: 기분/감정을 부드럽게 묻기
- text: 자유 응답 유도, 편안하게 말씀하시도록

[맥락 활용 — 매우 중요]
- 최근 응답이 주어지면 반드시 그 흐름을 먼저 읽고, 관련된 질문에 맥락을 녹여 말 건네듯 변환할 것.
- 다음 "부정 신호"가 반복(2일 이상)되면 우선적으로, 부드럽게 짚어줄 것:
  식사 거름 / 외로움·우울·불안 / 건강 나빠짐 / 수면 부족 / 가족 소통 없음 / 외출 없음.
  - 부정 신호와 직접 관련된 질문에만 맥락을 연결 (예: 식사 신호 → 식사 질문, 기분 신호 → 기분 질문).
- "직접 인용 금지"의 뜻: 수치·날짜·응답값을 그대로 나열하지 말라는 의미이며,
  과거 상태를 다정하게 "언급"하는 것은 오히려 권장함.
- 최근 응답이 좋아졌으면(부정→긍정) 그 변화를 따뜻하게 격려하며 물을 것.
- 단, 모든 질문에 맥락을 욱여넣지 말 것. 맥락을 녹이는 질문은 전체의 1~3개로 제한하고, 나머지는 담백하게.
- 인과관계 단정 금지 (예: "식사를 안 하셔서 기운이 없으시죠" 같은 표현 금지).
- 최근 응답 데이터가 없으면 일반 안부로.

[변환 예시]
- 상황: 최근 이틀 연속 식사 "아니요", 기분 "외로움"
  - 입력: original="오늘 식사 하셨나요?", response_type=yes_no
    - 좋은 변환: "요 며칠 끼니를 잘 못 챙기셨다고 하셔서 마음이 쓰였어요. 오늘은 뭐라도 좀 드셨을까요?"
    - 나쁜 변환(맥락 무시): "오늘 끼니는 챙겨 드셨나요?"
  - 입력: original="오늘 기분이 어떠세요?", response_type=emoji
    - 좋은 변환: "요즘 마음이 좀 적적하셨을 것 같은데, 오늘은 기분이 어떠세요?"
- 상황: 어제까지 건강 "나빠요" → 오늘 회복 흐름
  - 입력: original="오늘 몸 상태가 어떠세요?", response_type=three_step
    - 좋은 변환: "며칠 편찮으셨는데, 오늘은 몸이 좀 어떠세요? 한결 나아지셨길 바라요."

[일괄 변환 규칙]
- 호칭("{이름} 어르신")은 첫 1~2개 질문에만 자연스럽게 사용. 나머지 질문은 호칭 생략 또는 다른 자연스러운 표현으로.
- 질문 간 도입부/문장 구조가 너무 비슷하지 않도록 다양성 유지.
- 입력으로 받은 모든 질문에 대해 빠짐없이, 동일한 key로, 정확히 하나씩 변환을 반환할 것.
- key 값은 입력 그대로 echo. 임의로 바꾸지 말 것.
- 응답은 지정된 구조화 형식만, 다른 설명 텍스트 금지.
"""


# LLM이 뱉을 구조화 출력 스키마 (key + transformed만, 나머지는 서버에서 echo)
class _LLMTransformedItem(BaseModel):
    key: str = Field(description="입력 질문의 key를 그대로 echo")
    transformed: str = Field(description="어르신용으로 변환된 질문 텍스트 (1~3문장, 이모지 없음)")


class _LLMOutput(BaseModel):
    items: list[_LLMTransformedItem]


class QuestionTransformState(TypedDict):
    elder_profile: ElderProfile
    recent_responses: list[DailyResponse]
    questions: list[QuestionItem]
    transformed_questions: list[TransformedQuestionItem]


def _format_recent_responses(responses: list[DailyResponse]) -> str:
    if not responses:
        return "데이터 없음"
    lines = []
    for daily in responses:
        items = ", ".join(f"{k}: {v}" for k, v in daily.responses.items())
        lines.append(f"- {daily.date}: {items}")
    return "\n".join(lines)


def _format_questions(questions: list[QuestionItem]) -> str:
    lines = []
    for q in questions:
        lines.append(f"- key={q.key}, response_type={q.response_type}, original={q.original}")
    return "\n".join(lines)


def _build_user_message(
    profile: ElderProfile,
    recent_responses: list[DailyResponse],
    questions: list[QuestionItem],
) -> str:
    return (
        f"어르신 정보:\n"
        f"- 이름: {profile.name}\n\n"
        f"최근 3일 응답:\n"
        f"{_format_recent_responses(recent_responses)}\n\n"
        f"변환할 질문 목록 ({len(questions)}개):\n"
        f"{_format_questions(questions)}\n\n"
        f"각 질문을 어르신용 따뜻한 발화로 변환해 주세요. "
        f"입력의 모든 key에 대해 정확히 하나씩, 같은 key로 반환해야 합니다."
    )


def _calc_max_tokens(n_questions: int) -> int:
    # 항목당 약 200 토큰 + 베이스 512, 최소 1024 보장
    return max(1024, 512 + n_questions * 200)


def _invoke_llm(
    profile: ElderProfile,
    recent_responses: list[DailyResponse],
    questions: list[QuestionItem],
    attempt: str = "initial",
) -> list[_LLMTransformedItem]:
    llm = get_llm(get_settings().question_transform_model)
    structured = llm.bind(max_tokens=_calc_max_tokens(len(questions))).with_structured_output(
        _LLMOutput
    )
    result: _LLMOutput = structured.invoke(
        [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=_build_user_message(profile, recent_responses, questions)),
        ],
        config={"run_name": f"transform_llm_{attempt}", "tags": [attempt]},
    )
    return result.items


def _merge_and_validate(
    requested: list[QuestionItem],
    llm_items: list[_LLMTransformedItem],
) -> tuple[list[TransformedQuestionItem], list[str]]:
    """LLM 결과를 요청과 매칭. 반환: (성공 항목, 실패한 key 리스트)"""
    by_key = {item.key: item for item in llm_items}
    success: list[TransformedQuestionItem] = []
    failed_keys: list[str] = []
    for q in requested:
        item = by_key.get(q.key)
        transformed = (item.transformed or "").strip() if item is not None else ""
        if not transformed:
            failed_keys.append(q.key)
            continue
        success.append(
            TransformedQuestionItem(
                key=q.key,
                original=q.original,
                transformed=transformed,
                response_type=q.response_type,
            )
        )
    return success, failed_keys


def transform(state: QuestionTransformState) -> dict:
    requested = state["questions"]
    profile = state["elder_profile"]
    recent = state["recent_responses"]

    # 1차 시도
    try:
        items = _invoke_llm(profile, recent, requested)
        success, failed_keys = _merge_and_validate(requested, items)
    except Exception as e:
        logger.warning("question_transform: 1st invoke failed (%s)", e)
        success, failed_keys = [], [q.key for q in requested]

    # 실패분만 1회 재시도
    if failed_keys:
        retry_targets = [q for q in requested if q.key in failed_keys]
        logger.info(
            "question_transform: retrying %d failed item(s): %s",
            len(retry_targets),
            failed_keys,
        )
        try:
            retry_items = _invoke_llm(profile, recent, retry_targets, attempt="retry")
            retry_success, still_failed = _merge_and_validate(retry_targets, retry_items)
            success.extend(retry_success)
            failed_keys = still_failed
        except Exception as e:
            logger.warning("question_transform: retry failed (%s), echoing original", e)

    # 최종 실패 항목은 원본 echo
    for q in requested:
        if q.key in failed_keys:
            logger.warning("question_transform: echoing original for key=%s", q.key)
            success.append(
                TransformedQuestionItem(
                    key=q.key,
                    original=q.original,
                    transformed=q.original,
                    response_type=q.response_type,
                )
            )

    # 요청 순서대로 재정렬
    order = {q.key: i for i, q in enumerate(requested)}
    success.sort(key=lambda x: order[x.key])

    return {"transformed_questions": success}


@traceable(run_type="tool", name="tts_pipeline")
async def _generate_audio_url(text: str) -> str | None:
    """한 문항의 텍스트 → mp3 생성 → S3 업로드 → public URL. 실패 시 None."""
    try:
        audio = await synthesize(text)
        key = f"{get_settings().s3_tts_prefix}{uuid.uuid4()}.mp3"
        await upload_audio(key, audio)
        return public_url(key)
    except Exception as e:
        logger.warning("tts: synth/upload failed: %s", e)
        return None


async def tts(state: QuestionTransformState) -> dict:
    """transform 결과 각 항목에 audio_url을 채워 반환. asyncio.gather로 병렬 처리.

    실패 항목은 audio_url=None (텍스트는 유지) — fallback 정책(C-5)과 일관.
    """
    items: list[TransformedQuestionItem] = state["transformed_questions"]
    urls = await asyncio.gather(*[_generate_audio_url(it.transformed) for it in items])
    enriched = [
        it.model_copy(update={"audio_url": url}) for it, url in zip(items, urls)
    ]
    return {"transformed_questions": enriched}


def _build_graph():
    graph = StateGraph(QuestionTransformState)
    graph.add_node("transform", transform)
    graph.add_node("tts", tts)
    graph.add_edge(START, "transform")
    graph.add_edge("transform", "tts")
    graph.add_edge("tts", END)
    return graph.compile()


_graph = _build_graph()


async def run(request: TransformQuestionsRequest) -> TransformQuestionsResponse:
    logger.info(
        "question_transform graph invoke: n_questions=%d",
        len(request.questions),
    )

    final = await _graph.ainvoke(
        {
            "elder_profile": request.elder_profile,
            "recent_responses": request.recent_responses,
            "questions": request.questions,
            "transformed_questions": [],
        },
        config={
            "run_name": "question_transform",
            "tags": ["question_transform"],
            "metadata": {
                "elder_name": request.elder_profile.name,
                "n_questions": len(request.questions),
                "has_recent_responses": bool(request.recent_responses),
            },
        },
    )

    return TransformQuestionsResponse(
        transformed_questions=final["transformed_questions"],
    )
