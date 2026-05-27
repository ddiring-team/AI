# 띠링 프로젝트 - AI 파트 아키텍처 설계

> 2단계: 아키텍처 설계 (Architecture)
>
> 사전 문서: `ai-spec.md` (1단계 요구사항 명세)

---

## A. 시스템 전체 구조

### A-1. 전체 데이터 흐름 (질문 변환 시나리오)

설문 시작 시 **AI 호출 1회**로 그날의 전체 질문을 일괄 변환. 어르신 응답 도중에는 AI 미호출.

```
┌───────────────────────────────────────────────────────────────────┐
│ [Pre-warming 박스] (Spring팀과 협의 필요 — 권장 운영 패턴)         │
│                                                                   │
│ Spring 스케줄러가 어르신 알림 발송 N분 전(예: 5분) AI에 미리 호출  │
│ → 변환 결과를 Spring DB에 캐싱(key={elder_id, date}, TTL ~4h)     │
│ → 어르신이 설문 시작 클릭하는 순간 대기시간 0초                    │
└───────────────────────────────────────────────────────────────────┘

[설문 본 흐름]

Spring DB 조회
    ├─ 어르신 프로필 (카테고리 1, 2)
    ├─ 오늘의 원본 질문 목록 (체크리스트 템플릿)
    └─ 최근 3일 응답
    ↓
Spring → AI: POST /ai/transform-questions
    {
      elder_profile,
      recent_responses[],
      questions[]  // 1~20개, key unique
    }
    ↓
AI 내부 처리 (stateless):
    [transform 노드]
    1. Pydantic 검증 (key unique, 개수, 포맷)
    2. 프롬프트 조립 (프로필 + 최근 응답 + 질문 목록)
    3. ChatAnthropic.with_structured_output 1회 호출
    4. 응답 검증 → 실패분만 1회 재시도 → 그래도 실패면 원본 echo
    5. 요청 순서대로 재정렬
    [tts 노드]
    6. 변환된 텍스트 N개를 asyncio.gather로 병렬 처리
       - OpenAI gpt-4o-mini-tts 호출 → mp3 바이너리
       - S3 PutObject (key: tts/{uuid4}.mp3, IAM User access key 인증)
       - public URL 빌드 (서명 없음 — 버킷 public 정책에 의존, 영구 유효)
    7. 항목별 실패 시 audio_url=None (텍스트는 유지)
    ↓
AI → Spring: { transformed_questions[] }  // 각 항목에 audio_url 포함
    ↓
Spring: 결과 캐싱 (DB) + 어르신 알림 발송
    ↓
[어르신 설문 진행]
    Frontend ← Spring: GET /api/elders/{id}/today-checklist
                       (캐시된 변환 결과 일괄 반환)
    Frontend: Q1 → A1 → POST /api/answers (Spring 자체)
              Q2 → A2 → POST /api/answers
              ...        ※ 이 구간 AI 호출 0번
    ↓
[설문 완료 / 즉시 위험 응답 발생 시]
    Spring → AI: POST /ai/risk-message    (즉시 위험)
    Spring → AI: POST /ai/daily-summary   (설문 완료)
    Spring → AI: POST /ai/weekly-report   (주간 정기)
```

### A-2. 데이터 전달 방식: **Push 방식** (잠정)

Spring이 AI 호출 시 필요한 데이터를 모아서 한 번에 전달.

**근거:**
- AI 파트 단순화 (외부 의존성 ↓, 순수 함수에 가까움)
- 책임 경계 명확 (Spring: 데이터 수집 / AI: 계산)
- 디버깅/테스트 용이
- 데이터 크기 작음 (어르신 프로필 + 3일치 응답 = 1KB 미만)
- AI 서버 보안 단순화 (외부 통신 없음)

**상태**: Spring팀 합의 대기. AI 측은 Push 가정으로 Phase 1 구현 완료

**합의 시 같이 정해야 할 것들:**
- Push 방식 채택 동의
- AI 호출 시점
- 요청/응답 페이로드 스키마
- 에러 핸들링 정책
- 타임아웃 설정
- AI 서버 다운 시 폴백

### A-3. 배포 환경

- **인프라**: AWS EC2
- **컨테이너**: Docker
- **CI/CD**: GitHub Actions

### A-4. LLM 선택 (확정)

| 그래프 | 모델 | 모델 ID |
|--------|------|---------|
| question_transform | Claude Haiku 4.5 | claude-haiku-4-5-20251001 |
| risk_message | Claude Haiku 4.5 | claude-haiku-4-5-20251001 |
| daily_summary | Claude Haiku 4.5 | claude-haiku-4-5-20251001 |
| weekly_report | Claude Sonnet 4.6 | claude-sonnet-4-6 |

- 고빈도/단순 작업은 Haiku로 비용/속도 확보
- 패턴 분석(weekly)만 Sonnet으로 추론 품질 확보
- LangChain 통합: `langchain-anthropic` 패키지

---

## B. LangGraph 그래프 설계

### B-1. 그래프 분리: 4개 독립 그래프

각 출력 종류별로 그래프를 분리. State 스키마, 호출 빈도, 비용이 모두 다르기 때문.

```
app/agents/
├── question_transform_graph.py
├── risk_message_graph.py
├── daily_summary_graph.py
└── weekly_report_graph.py
```

### B-2. 질문 변환 그래프 (stateless 일괄 변환 + TTS)

```
START → transform → tts → END
```

**구조**: 2노드, stateless (checkpointer 없음). 설문 1회당 transform 1콜(LLM) + TTS N콜(병렬).
transform은 sync, tts는 async — LangGraph 혼합 지원, 그래프는 `ainvoke`로 호출.

**transform 노드 내부 흐름** (sync):

1. 시스템 프롬프트 + 유저 프롬프트(프로필 + 최근 3일 응답 + 질문 목록) 조립
2. `ChatAnthropic.with_structured_output(_LLMOutput)`로 JSON 강제 출력
3. `max_tokens = max(1024, 512 + N * 200)` 동적 설정 (출력 truncate 방지)
4. 응답 검증: 요청 `key` 집합 == 응답 `key` 집합, 빈 `transformed` 검출
5. 실패 항목만 1회 재시도
6. 재시도도 실패하면 해당 항목만 `transformed = original`로 echo
7. 요청 순서대로 재정렬해 반환

**tts 노드 내부 흐름** (async, asyncio.gather로 N문항 병렬):

1. 각 `transformed` 텍스트별로:
   - OpenAI `gpt-4o-mini-tts` 비동기 호출 → mp3 바이너리
   - `instructions` 파라미터로 어르신 친화 톤 고정 (config.py)
   - S3 PutObject (key: `tts/{uuid4}.mp3`, ContentType=`audio/mpeg`)
   - `public_url`로 서명 없는 직접 URL 빌드 — 버킷 public 정책에 의존 (영구 유효)
2. 항목별 실패 시 `audio_url = None` (텍스트는 유지) — fallback 정책(C-5)과 일관
3. 결과는 `TransformedQuestionItem.audio_url`에 채워 반환

**시스템 프롬프트 핵심 규칙**:

- 호칭("{이름} 어르신")은 첫 1~2개 질문에만 (도입부 반복 방지)
- 1~3문장 자동 조절, 이모지 금지, 의학적 단정 금지
- 응답 타입별 발화 형식 분기 (yes_no는 닫힌 형, three_step은 "어떠세요?" 형 등)
- 최근 응답은 맥락 참조만, 직접 인용 금지
- 모든 입력 key에 대해 빠짐없이 동일 key로 정확히 하나씩 변환

### B-3. 알림 문구 그래프 (stateless)

```
START → generate_message → END
```

Spring이 룰로 감지한 위험 정보를 받아 따뜻한 한 문장으로 변환.

### B-4. 일일 요약 그래프 (stateless)

```
START → summarize → END
```

오늘 설문 전체를 단순 요약. 패턴 분석은 주간 리포트에서 처리.

### B-5. 주간 리포트 그래프 (stateless)

```
START → aggregate_stats → detect_patterns → generate_report → END
```

**노드별 역할:**

1. **aggregate_stats** (코드 기반, LLM 사용 안 함)
   - 7일치 응답을 카테고리별로 집계
   - 숫자/날짜 계산은 코드로 처리 (LLM의 환각 방지)

2. **detect_patterns** (LLM 사용)
   - aggregate_stats 결과를 받아 미묘한 패턴 해석
   - Pydantic으로 출력 구조화

3. **generate_report** (LLM 사용)
   - 통계 + 패턴 → 보호자용 자연어 리포트

**detect_patterns 환각 방어 4종:**

1. **Pydantic 출력 구조화**
   ```python
   class Pattern(BaseModel):
       category: str  # 보호자 커스터마이징 허용. 후처리에서 stats 카테고리와 매칭 검증
       observation: str
       severity: Literal["info", "warning"]  # critical 같은 강한 표현 제외
       evidence_dates: list[DateStr]  # "YYYY-MM-DD" 패턴 강제 + 후처리에서 실제 입력 날짜와 매칭
   ```

2. **프롬프트 명시적 제약**
   - 입력 데이터에 있는 카테고리만 분석
   - 의학적 진단/진료 권고 금지
   - 인과관계 단정 금지
   - 추측이나 일반화 금지

3. **통계와 분리**
   - 숫자 세기, 날짜 계산은 aggregate_stats에서 코드로 처리
   - detect_patterns는 결과를 받아 해석만

4. **후처리 검증**
   - evidence_dates가 실제 입력에 있는 날짜인지 확인
   - category가 입력에 있는 카테고리인지 확인
   - 금지어 포함 여부 체크 — 현재 `["진단", "처방", "임상"]`. 매칭 시 해당 패턴 폐기

### B-6. Checkpointer

| 그래프 | Checkpointer 사용 |
|--------|------------------|
| 질문 변환 | 없음 (stateless) — 일괄 변환 전환으로 SqliteSaver 제거 |
| 알림 문구 | 없음 (stateless) |
| 일일 요약 | 없음 (stateless) |
| 주간 리포트 | 없음 (stateless) |

**상태**: 모든 그래프 stateless. `session_id` / `thread_id` 미사용.

**향후 재도입 시 참고**: 응답 적응형 분기(어르신 답변에 따라 다음 질문 톤 조정 등)나 멀티턴 대화 도입이 필요해질 경우 SqliteSaver 복원 검토. 그 시점에 C-2(영속화)·C-3(운영 주의사항)도 함께 활성화.

---

## C. 메모리 연결 방식

### C-1. 데이터 흐름 정리

| 종류 | 저장소 | 접근 방식 |
|------|-------|---------|
| 정적 프로필 (카테고리 1, 2) | Spring MySQL | Push로 받음 (요청 페이로드 포함) |
| 일자 단위 단기기억 (3일) | Spring MySQL | Push로 받음 (요청 페이로드 포함) |
| 세션 단기기억 | — | 현재 미사용 (B-6 참고) |

A-2 (Push 방식) 결정에 따라 AI 파트는 외부 호출 없음. AI 측 영속 저장소도 없음 — 완전 stateless.

### C-2. SQLite 영속화: Docker volume *(현재 미사용 — 향후 재도입 시 참고)*

> ⚠️ 일괄 변환 전환으로 SqliteSaver 제거. 아래는 향후 재도입 시 참고용 보존 메모.

```yaml
volumes:
  - ./data:/app/data    # 개발. 운영(EC2) 경로는 배포 단계에서 결정
```

**근거 (재도입 시):**

- 컨테이너 재시작/재배포 시 데이터 보존
- 설문 진행 중 컨테이너 재시작되어도 세션 유지
- 단일 EC2 운영 가정에 적합

### C-3. SQLite 운영 시 주의사항 *(현재 미사용 — 향후 재도입 시 참고)*

- **동시성**: SQLite는 동시 쓰기 약함. 트래픽 많아지면 Redis 전환 검토.
- **백업**: volume 백업 정책 필요
- **정리**: 오래된 thread 주기적 삭제 (cron 또는 배포 시)

### C-4. State 스키마 (그래프별)

**질문 변환 그래프** (stateless 일괄)
```python
class QuestionTransformState(TypedDict):
    elder_profile: ElderProfile
    recent_responses: list[DailyResponse]
    questions: list[QuestionItem]                       # 입력: 원본 질문 목록
    transformed_questions: list[TransformedQuestionItem]  # 출력: 변환된 질문 목록
```

**알림 문구 그래프**
```python
class RiskMessageState(TypedDict):
    elder_profile: ElderProfile
    risk_info: RiskInfo
    message: str
    severity: Severity
```

**일일 요약 그래프**
```python
class DailySummaryState(TypedDict):
    elder_profile: ElderProfile
    daily_response: DailyResponse
    summary: str
    highlights: list[str]
```

**주간 리포트 그래프**
```python
class WeeklyReportState(TypedDict):
    elder_profile: ElderProfile
    weekly_responses: list[DailyResponse]
    start_date: DateStr
    end_date: DateStr
    stats: dict              # aggregate_stats가 채움
    patterns: list[Pattern]  # detect_patterns가 채움 (검증 통과한 것만)
    report: str              # generate_report가 채움
```

### C-5. Fallback 정책

**케이스 1: recent_responses 없음 (어르신 신규 등록 첫날)**

- 빈 리스트로 처리
- 단기 맥락 없이 일반적인 톤으로 질문 변환
- 프롬프트에 "최근 응답 데이터 없으면 일반 안부로" 가이드 추가

**케이스 2: LLM이 일부 항목을 누락하거나 빈 `transformed`를 반환**

- 응답 검증에서 실패한 `key`만 추출
- 실패 항목만 모아 1회 재시도 (전체 재호출 아님)
- 재시도 후에도 실패한 항목은 `transformed = original`로 echo
- 한 항목이라도 살아나면 200 응답 (전체 503 회피)

**케이스 3: Anthropic API 호출 자체 실패 (네트워크/장애)**

- 1차 호출에서 예외 → 전체를 실패로 간주, 재시도 1회 시도
- 재시도도 예외 → 모든 항목을 원본 echo로 채워 200 반환
- 운영 모니터링: 호출 실패율·echo 비율을 별도 로깅

**케이스 4: 어르신 프로필이 비어 있음**

- 호칭 기본값 "어르신" 사용
- 일반 톤으로 처리

> 현재 ElderProfile.name이 필수라 이 케이스 불발생. 향후 name optional화 시 적용.

---

## D. FastAPI 엔드포인트

### D-1. 엔드포인트 목록

```
POST /ai/transform-questions  # 질문 일괄 변환 (설문 1회당 1콜)
POST /ai/risk-message         # 위험 알림 문구
POST /ai/daily-summary        # 일일 요약
POST /ai/weekly-report        # 주간 리포트
GET  /health                  # 헬스체크
```

**경로**: `/ai` prefix 확정 (Spring팀 협의 시 변경 가능)

### D-2. 요청/응답 스키마 (Pydantic)

#### 공통 모델

```python
DateStr = Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]


class ElderProfile(BaseModel):
    # Phase 1: name만. 추후 Spring팀 합의 후 확장
    name: str


class DailyResponse(BaseModel):
    date: DateStr  # "2026-05-07"
    responses: dict[str, str]  # {"식사": "예", "기분": "외로움"}
```

#### 1. POST /ai/transform-questions

**개요**: 설문 시작 시 그날의 원본 질문 목록을 한 번에 받아 어르신용 발화로 일괄 변환. stateless — `session_id` 미사용.

```python
MAX_QUESTIONS_PER_REQUEST = 20


ResponseType = Literal["yes_no", "three_step", "multi_select", "emoji", "text"]


class QuestionItem(BaseModel):
    key: str = Field(min_length=1)            # Spring 식별자 (AI는 echo)
    original: str = Field(min_length=1)
    response_type: ResponseType


class TransformedQuestionItem(BaseModel):
    key: str
    original: str
    transformed: str
    response_type: ResponseType
    audio_url: str | None = None    # S3 public URL (서명 없음, 영구). TTS/S3 실패 시 None


class TransformQuestionsRequest(BaseModel):
    elder_profile: ElderProfile
    recent_responses: list[DailyResponse]      # 최근 3일 권장 (스키마 상한은 없음)
    questions: list[QuestionItem] = Field(min_length=1, max_length=MAX_QUESTIONS_PER_REQUEST)

    @model_validator(mode="after")
    def check_unique_keys(self):
        keys = [q.key for q in self.questions]
        if len(keys) != len(set(keys)):
            raise ValueError("questions[].key must be unique within a request")
        return self


class TransformQuestionsResponse(BaseModel):
    transformed_questions: list[TransformedQuestionItem]
```

**응답 보장**:

- 요청 `questions[]` 순서와 동일한 순서
- 요청 `key` 집합 == 응답 `key` 집합 (서버 측 검증·재정렬)
- `original` / `response_type` echo
- LLM이 일부 항목을 누락하거나 빈 문자열을 뱉으면 1회 재시도, 그래도 실패 시 해당 항목만 `transformed = original`로 echo
- **`audio_url`**: tts 노드에서 항목별 TTS+S3 처리 결과. 항목별 실패 시 `null` (텍스트는 정상)

#### 2. POST /ai/risk-message

```python
class RiskInfo(BaseModel):
    type: Literal["consecutive_no", "frequency", "immediate"]
    category: str
    details: dict


class RiskMessageRequest(BaseModel):
    elder_profile: ElderProfile
    risk_info: RiskInfo


class RiskMessageResponse(BaseModel):
    message: str
    severity: Literal["info", "warning"]
```

#### 3. POST /ai/daily-summary

```python
class DailySummaryRequest(BaseModel):
    elder_profile: ElderProfile
    daily_response: DailyResponse  # DailyResponse 재활용 (Option B)


class DailySummaryResponse(BaseModel):
    summary: str
    highlights: list[str]
```

#### 4. POST /ai/weekly-report

```python
class WeeklyReportRequest(BaseModel):
    elder_profile: ElderProfile
    start_date: DateStr  # "2026-05-01"
    end_date: DateStr    # "2026-05-07"
    weekly_responses: list[DailyResponse]

    # 교차 검증: start_date <= end_date
    @model_validator(mode="after")
    def check_date_order(self):
        if self.start_date > self.end_date:
            raise ValueError("start_date must be <= end_date")
        return self


class Pattern(BaseModel):
    category: str
    observation: str
    severity: Literal["info", "warning"]
    evidence_dates: list[DateStr]


class WeeklyReportResponse(BaseModel):
    report: str
    stats: dict
    patterns: list[Pattern]
```

### D-3. 공통 사항

#### 에러 응답 포맷

```python
ErrorCode = Literal["INVALID_INPUT", "LLM_TIMEOUT", "INTERNAL_ERROR", "LLM_API_FAILURE"]


class ErrorResponse(BaseModel):
    error_code: ErrorCode
    message: str
    detail: Optional[dict] = None
```

#### HTTP 상태 코드

- 200: 성공
- 400: 입력 검증 실패
- 408: LLM 타임아웃
- 500: 내부 오류
- 503: LLM API 장애

#### 타임아웃 정책

| 엔드포인트 | 권장 타임아웃 |
|----------|------------|
| /ai/transform-questions | 20초 (TTS 병렬 N콜 + S3 업로드 포함) |
| /ai/risk-message | 5초 |
| /ai/daily-summary | 10초 |
| /ai/weekly-report | 30초 |

### D-4. CORS

비활성화 (Spring만 호출, 프론트는 직접 호출하지 않음)

### D-5. API 문서

`/docs` 항상 노출 (FastAPI 자동 생성 Swagger UI)

---

## 결정 사항 요약

### ✅ 결정 완료

- 시스템 흐름: Spring → AI(LangGraph) → Spring
- 데이터 전달: Push 방식 (Spring팀 합의 대기, AI 측 구현 완료)
- 배포: AWS EC2 + Docker + GitHub Actions
- 그래프 구조: 4개 독립 그래프 — **모두 stateless**
- **질문 변환: transform 1콜(LLM) + tts N콜(병렬)**. 2노드 (transform → tts), structured output, 검증·재시도·echo fallback 내장
- **TTS**: OpenAI `gpt-4o-mini-tts` (voice=`nova`, instructions로 어르신 톤 고정, mp3)
- **오디오 저장**: AWS S3 (`ddiring-bucket`, prefix=`tts/`), key=`tts/{uuid4}.mp3` — 캐싱 없음 (Phase 1)
- **S3 인증**: 업로드는 IAM User access key (`AWS_S3_ACCESS_KEY_ID/SECRET`), GET은 **버킷 public 정책에 의존** — 응답 `audio_url`은 서명 없는 직접 URL(영구). 향후 보안 강화 시 presigned URL + private 버킷으로 전환 검토
- **엔드포인트 async화**: `/ai/transform-questions`만 async (TTS 병렬을 위해). 다른 그래프는 sync 유지
- 주간 리포트: 3노드 (aggregate_stats → detect_patterns → generate_report)
- 환각 방어 4종 적용 (Pydantic + 프롬프트 제약 + 통계 분리 + 후처리 검증)
- **Checkpointer: 모든 그래프 미사용** (질문 변환 SqliteSaver 제거)
- **SQLite 영속화: 현재 미사용** (향후 응답 적응형 흐름 재도입 시 재검토)
- Fallback 정책: recent_responses 없음 / LLM 부분 실패(재시도+echo) / API 호출 실패(전체 echo) / 프로필 없음
- API 스키마: Pydantic으로 정의 + DateStr 패턴 검증 + `questions[]` 1~20개·key unique 강제
- ElderProfile Phase 1: name만 (추후 확장)
- CORS: 비활성화
- /docs: 항상 노출
- **LLM 선택**: Haiku 4.5(transform/risk/daily) + Sonnet 4.6(weekly)
- **엔드포인트 경로**: `/ai` prefix 확정. 질문 변환은 `/ai/transform-questions` (복수형)
- **session_id 미사용**: AI 측 상태 보유 없음
- **에러 코드**: 4종 (INVALID_INPUT, LLM_TIMEOUT, INTERNAL_ERROR, LLM_API_FAILURE)
- **타임아웃 권장**: transform-questions 15초, risk-message 5초, daily-summary 10초, weekly-report 30초

### ⏳ 추후 결정/협의 필요

- Spring팀과 Push 방식 최종 합의
- **질문 변환 Pre-warming 시점 / 캐싱 정책 (TTL, 강제 재생성 조건)** — Spring팀과 협의
- **즉시 위험 응답 발생 시 후속 질문 처리 룰** — Spring팀과 협의
- 에러 핸들러 HTTP 매핑 구현 (현재 스키마만 정의, 매핑 미구현)
- ElderProfile 추가 필드 확장 시점
- 응답 적응형 흐름(어르신 답변 기반 다음 질문 톤 조정) 도입 여부 — 도입 시 SqliteSaver 복원 검토
