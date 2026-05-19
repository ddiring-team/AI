# 띠링 프로젝트 - AI 파트 아키텍처 설계

> 2단계: 아키텍처 설계 (Architecture)
>
> 사전 문서: `ai-spec.md` (1단계 요구사항 명세)

---

## A. 시스템 전체 구조

### A-1. 전체 데이터 흐름 (질문 변환 시나리오)

```
[어르신이 설문 시작]
    ↓
프론트 → Spring: "설문 시작할게"
    ↓
Spring → AI: 질문 변환 요청
    ├─ 어르신 ID
    ├─ 원본 질문
    ├─ 응답 타입
    ├─ 어르신 프로필 (Spring DB에서 조회)
    ├─ 최근 3일 응답 (Spring DB에서 조회)
    └─ session_id (단기기억용)
    ↓
AI 내부 처리:
    1. SQLite에서 세션 단기기억 로드 (LangGraph checkpointer)
    2. LangGraph 실행 → 변환된 질문 생성
    3. 세션 단기기억 업데이트
    ↓
AI → Spring: 변환된 질문 텍스트 반환
    ↓
Spring → 프론트: 질문 + 응답 타입 전달
    ↓
프론트: 화면 렌더링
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

### B-2. 질문 변환 그래프 (with SQLite checkpointer)

```
START → transform → END
```

**Phase 1 구조:**
- 단일 노드로 변환 처리
- 시스템 프롬프트로 제약 강하게 (이모지 금지, 1~3문장, 톤 가이드 등)

**Phase 2 (추후 확장):**
- 검증 노드 추가 검토
- 검증 항목: 이모지 포함 여부, 문장 수, 호칭, 금지어
- 검증 실패 시 1회 재시도, 또 실패 시 원본 반환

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
| 질문 변환 | SQLite (LangGraph SqliteSaver) |
| 알림 문구 | 없음 (stateless) |
| 일일 요약 | 없음 (stateless) |
| 주간 리포트 | 없음 (stateless) |

**thread_id 정책**: `session_id` 사용 (한 설문 세션 = 한 thread). Spring이 session_id 결정해서 호출 시 전달

---

## C. 메모리 연결 방식

### C-1. 데이터 흐름 정리

| 종류 | 저장소 | 접근 방식 |
|------|-------|---------|
| 정적 프로필 (카테고리 1, 2) | Spring MySQL | Push로 받음 (요청 페이로드 포함) |
| 일자 단위 단기기억 (3일) | Spring MySQL | Push로 받음 (요청 페이로드 포함) |
| 세션 단기기억 | AI 로컬 SQLite | LangGraph checkpointer 자동 관리 |

A-2 (Push 방식) 결정에 따라 AI 파트는 외부 호출 없음.

### C-2. SQLite 영속화: Docker volume

```yaml
volumes:
  - ./data:/app/data    # 개발. 운영(EC2) 경로는 배포 단계에서 결정
```

**근거:**
- 컨테이너 재시작/재배포 시 데이터 보존
- 설문 진행 중 컨테이너 재시작되어도 세션 유지
- 단일 EC2 운영 가정에 적합

### C-3. SQLite 운영 시 주의사항 (4단계 운영 단계에서 검토)

- **동시성**: SQLite는 동시 쓰기 약함. 트래픽 많아지면 Redis 전환 검토.
- **백업**: volume 백업 정책 필요
- **정리**: 오래된 thread 주기적 삭제 (cron 또는 배포 시)

### C-4. State 스키마 (그래프별)

**질문 변환 그래프**
```python
class QuestionTransformState(TypedDict):
    elder_profile: ElderProfile
    recent_responses: list[DailyResponse]
    original_question: str
    response_type: ResponseType
    session_history: list[dict]  # [{"original": "...", "transformed": "..."}]
    transformed_question: str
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

**케이스 2: SQLite 락 또는 파일 손상**
- checkpointer 없이 일회성으로 그래프 실행 (graceful fallback)
- 단기기억 못 쓰지만 질문 변환은 계속 가능

**케이스 3: 어르신 프로필이 비어 있음**
- 호칭 기본값 "어르신" 사용
- 일반 톤으로 처리

> 현재 ElderProfile.name이 필수라 이 케이스 불발생. 향후 name optional화 시 적용.

---

## D. FastAPI 엔드포인트

### D-1. 엔드포인트 목록

```
POST /ai/transform-question   # 질문 변환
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
    # Phase 1: name + gender만. 추후 Spring팀 합의 후 확장
    name: str
    gender: Literal["M", "F"]


class DailyResponse(BaseModel):
    date: DateStr  # "2026-05-07"
    responses: dict[str, str]  # {"식사": "예", "기분": "외로움"}
```

#### 1. POST /ai/transform-question

```python
class TransformQuestionRequest(BaseModel):
    elder_id: str
    session_id: str
    elder_profile: ElderProfile
    recent_responses: list[DailyResponse]
    original_question: str
    response_type: Literal["yes_no", "three_step", "multi_select", "emoji", "text"]


class TransformQuestionResponse(BaseModel):
    transformed_question: str
    response_type: Literal["yes_no", "three_step", "multi_select", "emoji", "text"]
```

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
| /ai/transform-question | 5초 |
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
- 그래프 구조: 4개 독립 그래프
- 질문 변환: 단일 노드 (Phase 1), 검증 노드 추후 추가
- 주간 리포트: 3노드 (aggregate_stats → detect_patterns → generate_report)
- 환각 방어 4종 적용 (Pydantic + 프롬프트 제약 + 통계 분리 + 후처리 검증)
- Checkpointer: 질문 변환만 SQLite 사용
- SQLite 영속화: Docker volume (./data:/app/data)
- Fallback 정책 3종 (recent_responses 없음 / SQLite 실패 / 프로필 없음)
- API 스키마: Pydantic으로 정의 + DateStr 패턴 검증
- ElderProfile Phase 1: name + gender만 (추후 확장)
- CORS: 비활성화
- /docs: 항상 노출
- **LLM 선택**: Haiku 4.5(transform/risk/daily) + Sonnet 4.6(weekly)
- **엔드포인트 경로**: `/ai` prefix 확정
- **thread_id 정책**: session_id 사용
- **에러 코드**: 4종 (INVALID_INPUT, LLM_TIMEOUT, INTERNAL_ERROR, LLM_API_FAILURE)

### ⏳ 추후 결정/협의 필요

- Spring팀과 Push 방식 최종 합의
- 운영 환경(EC2) SQLite 경로 + 백업 정책
- ElderProfile 추가 필드 확장 시점
