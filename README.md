

<h1 align="center">띠링(Ddiring) — 노인 케어 및 정서 지원 서비스 (AI)</h1>

<p align="center">
  <img src="docs/assets/logo.png" alt="띠링 로고" width="100">
</p>

<p align="center">오늘도 괜찮으신가요?</p>



> 어르신의 일상을 따뜻하게 돌보는 커스텀 체크리스트 기반 케어 서비스, **띠링**의 AI 모듈입니다.

FastAPI + LangChain + LangGraph 기반의 LLM 오케스트레이션 서버입니다. Spring 백엔드가 데이터·DB·비즈니스 규칙을 담당하고, 본 AI 서버는 **상태를 저장하지 않는(stateless) 순수 LLM 처리**만 수행합니다. Spring이 필요한 데이터를 모두 담아 요청하면, AI는 가공된 결과만 반환하는 **Push 모델**입니다.

---

## 목차
- [주요 기능](#주요-기능)
- [아키텍처](#아키텍처)
- [기술 스택](#기술-스택)
- [폴더 구조](#폴더-구조)
- [시작하기](#시작하기)
- [환경 변수](#환경-변수)
- [API 명세](#api-명세)
- [설계 포인트](#설계-포인트)

---

## 주요 기능

4개의 핵심 기능이 각각 독립된 LangGraph 그래프로 구현되어 있습니다.

| 엔드포인트 | 기능 | 사용 모델 |
|---|---|---|
| `POST /ai/transform-questions` | 체크리스트 질문을 어르신께 드리는 따뜻한 말투로 변환하고 TTS 음성(mp3)을 생성 | Claude Haiku 4.5 + OpenAI TTS |
| `POST /ai/risk-message` | 위험 신호 감지 시 보호자에게 보낼 알림 문구 생성 | Claude Haiku 4.5 |
| `POST /ai/daily-summary` | 하루치 응답을 요약하고 하이라이트 키워드 추출 | Claude Haiku 4.5 |
| `POST /ai/weekly-report` | 7일간의 응답을 통계 집계·패턴 분석하여 종합 리포트 생성 | Claude Sonnet 4.6 |

---

## 아키텍처

```
[ Frontend ] ──▶ [ Spring Backend (데이터/DB/규칙) ] ──▶ [ AI Server (FastAPI) ]
                          ▲                                        │
                          └────────── 가공된 결과 반환 ◀───────────┘
```

- **Spring**: 체크리스트 데이터 보관, 위험 규칙 판정(예: 연속 "아니오"), 데이터 영속화
- **AI**: 전달받은 데이터를 LLM으로 가공 (질문 변환·요약·리포트·알림 문구)
- **외부 연동**: OpenAI TTS(음성 합성) · AWS S3(음성 파일 저장) · LangSmith(트레이싱)

각 기능은 `START → ... → END` 흐름의 LangGraph로 구성됩니다.

```
transform-questions :  START → transform → tts → END        (TTS는 asyncio 병렬 처리)
risk-message        :  START → generate_message → END
daily-summary       :  START → summarize → END
weekly-report       :  START → aggregate_stats → detect_patterns → generate_report → END
```

---

## 기술 스택

| 구분 | 사용 기술 |
|---|---|
| 언어 | Python 3.11 (slim) |
| 웹 프레임워크 | FastAPI 0.136, Uvicorn |
| LLM 오케스트레이션 | LangChain 1.2, LangGraph 1.1 |
| LLM | Claude (Anthropic) — Haiku 4.5 / Sonnet 4.6 |
| 음성 합성(TTS) | OpenAI `gpt-4o-mini-tts` |
| 스토리지 | AWS S3 (음성 파일), SQLite (LangGraph 체크포인트) |
| 관측성 | LangSmith |
| 실행 환경 | Docker, docker-compose |

---

## 폴더 구조

```
app/
├── main.py                # FastAPI 진입점, 라우터 등록, /health
├── api/
│   └── v1/
│       ├── routers.py     # v1 라우터 집계
│       └── endpoints/     # 엔드포인트별 라우터 (4개)
├── agents/                # LangGraph 그래프 (기능별 1파일)
│   ├── question_transform_graph.py
│   ├── risk_message_graph.py
│   ├── daily_summary_graph.py
│   └── weekly_report_graph.py
├── chains/                # LangChain 유틸 / 외부 클라이언트
│   ├── llm.py             # ChatAnthropic 팩토리 (모델별 캐싱)
│   ├── openai_tts.py      # OpenAI TTS 클라이언트
│   └── s3_client.py       # S3 업로드 / public URL 생성
├── schemas/               # Pydantic 입출력 스키마
├── core/                  # config(설정), logging(로깅)
├── db/ , models/          # 미사용 (DB는 Spring 담당)

docs/                      # 명세·아키텍처 문서 (ai-spec.md, ai-architecture.md, spring-ai-spec.md)
data/                      # LangGraph 체크포인트(SQLite)
```

---

## 시작하기

### 사전 준비
- Docker / docker-compose
- Anthropic, OpenAI API 키 및 AWS S3 자격 증명

### 실행

```bash
# 1. 환경 변수 파일 생성
cp .env.example .env
#   → .env 파일을 열어 API 키와 S3 자격 증명을 채워주세요.

# 2. 컨테이너 빌드 및 실행
docker-compose up -d
```

- 서버: `http://localhost:8000`
- 헬스 체크: `GET http://localhost:8000/health` → `{"status": "ok"}`
- API 문서(Swagger): `http://localhost:8000/docs`

개발 모드에서는 `./app` 디렉터리가 마운트되어 코드 변경 시 자동 리로드됩니다.

---

## 환경 변수

`.env.example`을 참고하여 `.env`를 작성합니다.

| 변수 | 설명 | 필수 |
|---|---|---|
| `ANTHROPIC_API_KEY` | Claude API 키 | ✅ |
| `OPENAI_API_KEY` | TTS용 OpenAI API 키 | ✅ |
| `AWS_S3_ACCESS_KEY_ID` / `AWS_S3_SECRET_ACCESS_KEY` | S3 IAM 자격 증명 | ✅ |
| `AWS_S3_BUCKET` | 음성 파일 저장 버킷 | ✅ |
| `AWS_S3_REGION` | S3 리전 (기본 `ap-northeast-2`) | |
| `LOG_LEVEL` | 로그 레벨 (기본 `INFO`) | |
| `QUESTION_TRANSFORM_MODEL` | 질문 변환 모델 (기본 Haiku 4.5) | |
| `RISK_MESSAGE_MODEL` | 위험 알림 모델 (기본 Haiku 4.5) | |
| `DAILY_SUMMARY_MODEL` | 일일 요약 모델 (기본 Haiku 4.5) | |
| `WEEKLY_REPORT_MODEL` | 주간 리포트 모델 (기본 Sonnet 4.6) | |
| `SQLITE_PATH` | LangGraph 체크포인트 경로 | |
| `LANGSMITH_TRACING` / `LANGSMITH_API_KEY` / `LANGSMITH_PROJECT` | LangSmith 트레이싱 설정 | |

---

## API 명세

모든 엔드포인트는 `/ai` 접두사 아래에 있습니다.

### 1. 질문 변환 — `POST /ai/transform-questions`

체크리스트 질문을 어르신께 드리는 따뜻한 말투로 변환하고, 각 질문에 대한 TTS 음성을 생성하여 S3에 업로드합니다.

**Request**
```json
{
  "elder_profile": { "name": "김순자" },
  "recent_responses": [
    { "date": "2026-06-07", "responses": { "식사": "예", "수면": "아니오" } }
  ],
  "questions": [
    { "key": "meal", "original": "오늘 식사 하셨나요?", "response_type": "yes_no" }
  ]
}
```

**Response**
```json
{
  "transformed_questions": [
    {
      "key": "meal",
      "original": "오늘 식사 하셨나요?",
      "transformed": "순자 어르신, 오늘 끼니는 잘 챙겨 드셨어요?",
      "response_type": "yes_no",
      "audio_url": "https://<bucket>.s3.<region>.amazonaws.com/tts/<uuid>.mp3"
    }
  ]
}
```
> `questions`는 1~20개. 변환 실패 항목은 1회 재시도 후 원문으로 대체되며, TTS/S3 실패 시 `audio_url`은 `null`로 반환되고 텍스트는 보존됩니다.

---

### 2. 위험 알림 문구 — `POST /ai/risk-message`

Spring이 위험을 감지했을 때(예: 연속 "아니오") 보호자에게 보낼 알림 문구를 생성합니다.

**Request**
```json
{
  "elder_profile": { "name": "김순자" },
  "risk_info": {
    "type": "consecutive_no",
    "category": "식사",
    "details": { "count": 3 }
  }
}
```

**Response**
```json
{
  "message": "최근 사흘간 식사를 거르고 계신 것 같아요. 한 번 연락해 보시는 건 어떨까요?",
  "severity": "warning"
}
```
> `type`: `consecutive_no` | `frequency` | `immediate` · `severity`: `info` | `warning`

---

### 3. 일일 요약 — `POST /ai/daily-summary`

하루 설문 응답을 보호자용 요약과 하이라이트 키워드로 정리합니다.

**Request**
```json
{
  "elder_profile": { "name": "김순자" },
  "daily_response": {
    "date": "2026-06-08",
    "responses": { "식사": "예", "수면": "아니오", "기분": "보통" }
  }
}
```

**Response**
```json
{
  "summary": "오늘은 식사를 잘 챙기셨고 기분도 보통이셨어요. 다만 잠은 잘 못 주무신 것 같아요.",
  "highlights": ["식사 양호", "수면 부족", "기분 보통"]
}
```
> `summary`는 2~3문장, `highlights`는 3~5개 키워드(없을 수 있음). 패턴 분석은 주간 리포트의 역할이라 여기서는 하지 않습니다.

---

### 4. 주간 리포트 — `POST /ai/weekly-report`

7일간의 응답을 통계로 집계하고 패턴을 분석하여 종합 리포트를 생성합니다.

**Request**
```json
{
  "elder_profile": { "name": "김순자" },
  "start_date": "2026-06-02",
  "end_date": "2026-06-08",
  "weekly_responses": [
    { "date": "2026-06-02", "responses": { "식사": "예", "수면": "아니오" } }
  ]
}
```

**Response**
```json
{
  "report": "이번 주 어르신은 식사를 대체로 잘 챙기셨습니다. 다만 수면은 주중 절반 이상 부족하셨어요. ...",
  "stats": {
    "date_range": { "start": "2026-06-02", "end": "2026-06-08", "days_with_response": 5, "total_days": 7 },
    "categories": ["수면", "식사"],
    "by_category": {
      "식사": {
        "timeline": [{ "date": "2026-06-02", "value": "예" }],
        "value_counts": { "예": 4, "아니오": 1 }
      }
    }
  },
  "patterns": [
    {
      "category": "수면",
      "observation": "주중 절반 이상 수면 부족이 관찰됩니다.",
      "severity": "warning",
      "evidence_dates": ["2026-06-02", "2026-06-04"]
    }
  ]
}
```
> 통계(`stats`)는 **코드로 집계**되고, 패턴(`patterns`)은 LLM이 추출하되 실제 통계·날짜와 대조 검증을 거칩니다.

---

## 설계 포인트

### 할루시네이션 방어 (주간 리포트)
의료적 과장·환각을 막기 위해 다단계 방어를 적용합니다.
1. **통계는 코드로 집계** — 수치는 LLM이 만들지 않고 `aggregate_stats` 노드에서 계산
2. **패턴 검증** — LLM이 추출한 패턴의 카테고리·근거 날짜가 실제 통계에 존재하는지 대조, 미존재 시 제거
3. **금지어 차단** — "진단", "처방", "임상" 포함 시 해당 패턴 제거
4. **severity 제한** — `info` / `warning`만 허용 (`critical`은 의도적으로 배제)

### Graceful Fallback (질문 변환)
- 변환 실패 항목은 1회 재시도 후에도 실패하면 **원문 그대로** 반환
- TTS/S3 실패 시 `audio_url`만 `null` 처리하고 **텍스트는 보존** → 음성이 없어도 서비스는 정상 동작

### Stateless 설계
- AI 서버는 DB를 직접 다루지 않으며, 요청에 필요한 모든 데이터를 Spring이 담아 전달
- 메모리 범위는 현재 Phase 1 기준 어르신 이름(호칭)만 사용

---

## 참고 문서
- 요구사항 명세: [docs/ai-spec.md](docs/ai-spec.md)
- 아키텍처: [docs/ai-architecture.md](docs/ai-architecture.md)
- Spring 연동 명세: [docs/spring-ai-spec.md](docs/spring-ai-spec.md)
