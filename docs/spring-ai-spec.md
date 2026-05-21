# 띠링 — Spring DB ↔ AI 연동 스펙

> 띠링 AI(FastAPI)와 Spring 백엔드 간 데이터 연동 명세.
> AI는 stateless — 모든 도메인 데이터는 Spring MySQL DB가 보유.

---

## 1. 전체 데이터 흐름

```
[Spring DB] ──조회──► [요청 페이로드] ──► [AI(FastAPI)] ──► [응답] ──► [Spring DB 저장]
```

- AI 호출 주소 (내부): `http://ddiring-ai:8000`
- 모든 날짜는 **KST 기준 `YYYY-MM-DD`** 형식
- API 명세는 Swagger 참조: `<AI_HOST>/docs`

---

## 2. 테이블 정의

### 2-1. `elder` — 어르신 (필수)

| 컬럼 | 타입 | 비고 | 예시 |
|---|---|---|---|
| `id` | BIGINT | PK, AUTO_INCREMENT | `1` |
| `name` | VARCHAR(50) | NOT NULL. **AI에 보낼 값** (호칭 생성용) | `"김순자"` |
| `created_at` | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | `2026-05-01 09:00:00` |
| (그 외 보호자_id, 생년월일, 알림시간 등) | - | Spring 자체 운영 컬럼 | - |

> AI는 `name` 1개만 사용.

---

### 2-2. `checklist_question` — 질문 마스터 (필수)

| 컬럼 | 타입 | 비고 | 예시 |
|---|---|---|---|
| `id` | BIGINT | PK, AUTO_INCREMENT | `1` |
| `elder_id` | BIGINT | FK → elder.id, NULL 허용 (전역 템플릿이면 NULL) | `1` 또는 `NULL` |
| `key` | VARCHAR(50) | NOT NULL. **AI에 보낼 식별자**. 영문 slug 권장 | `"meal"` |
| `original` | TEXT | NOT NULL. **AI에 보낼 원본 질문 텍스트** | `"오늘 식사 하셨나요?"` |
| `response_type` | VARCHAR(20) | NOT NULL. **AI에 보낼 응답 UI 타입** | `"yes_no"` |
| `sort_order` | INT | NOT NULL DEFAULT 0. 노출 순서 | `1` |
| `is_active` | BOOLEAN | NOT NULL DEFAULT TRUE. 활성 여부 | `TRUE` |
| `created_at` | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | `2026-05-01 09:00:00` |

**제약**:

- `UNIQUE (elder_id, key)` — 같은 어르신 내 key 중복 금지
- `response_type` ENUM: `yes_no` / `three_step` / `multi_select` / `emoji` / `text`

---

### 2-3. `daily_response` — 어르신 응답 (필수)

| 컬럼 | 타입 | 비고 | 예시 |
|---|---|---|---|
| `id` | BIGINT | PK, AUTO_INCREMENT | `100` |
| `elder_id` | BIGINT | FK → elder.id, NOT NULL | `1` |
| `date` | DATE | NOT NULL. **KST 기준 응답 날짜** | `"2026-05-20"` |
| `question_key` | VARCHAR(50) | NOT NULL. checklist_question.key 참조 | `"meal"` |
| `answer` | VARCHAR(100) | NOT NULL. 어르신이 입력한 답변 텍스트 | `"예"` / `"외로움"` |
| `created_at` | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP. 응답 시각 | `2026-05-20 09:15:30` |

**제약**:

- `UNIQUE (elder_id, date, question_key)` — 같은 날 같은 질문 중복 응답 금지
- `INDEX (elder_id, date)` — 일자별 조회 성능

**AI 페이로드 변환 예시** (Spring에서 묶어 보냄):

```json
{
  "date": "2026-05-20",
  "responses": { "식사": "예", "기분": "외로움", "수면": "보통" }
}
```

> ⚠️ `responses` dict의 key는 **AI 프롬프트 가독성을 위해 한글 카테고리명**을 권장. `question_key`(영문)와 1:1 매핑 테이블 필요 시 별도 컬럼 추가 가능.

---

### 2-4. `transformed_question_cache` — 변환 질문 캐시 (권장)

| 컬럼 | 타입 | 비고 | 예시 |
|---|---|---|---|
| `id` | BIGINT | PK, AUTO_INCREMENT | `1` |
| `elder_id` | BIGINT | FK → elder.id, NOT NULL | `1` |
| `date` | DATE | NOT NULL | `"2026-05-20"` |
| `question_key` | VARCHAR(50) | NOT NULL | `"meal"` |
| `transformed` | TEXT | NOT NULL. **AI 변환 결과** | `"김순자 어르신, 오늘 아침은 잘 챙겨 드셨어요?"` |
| `created_at` | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | `2026-05-20 08:55:00` |

**제약**:

- `UNIQUE (elder_id, date, question_key)`

**용도**: 같은 날 어르신이 앱 새로고침해도 같은 변환 결과를 보여주기 위함. 없으면 AI 비결정성 때문에 매번 텍스트가 달라짐.

---

### 2-5. `daily_summary_result` — 일일 요약 결과 (권장)

| 컬럼 | 타입 | 비고 | 예시 |
|---|---|---|---|
| `id` | BIGINT | PK, AUTO_INCREMENT | `1` |
| `elder_id` | BIGINT | FK → elder.id, NOT NULL | `1` |
| `date` | DATE | NOT NULL | `"2026-05-20"` |
| `summary` | TEXT | NOT NULL. AI 응답 `summary` | `"김순자 어르신은 오늘 식사를 잘 챙기셨고..."` |
| `highlights` | JSON | NOT NULL. AI 응답 `highlights[]` | `["식사 정상", "기분 저조", "수면 보통"]` |
| `created_at` | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | `2026-05-20 22:00:00` |

**제약**:

- `UNIQUE (elder_id, date)`

---

### 2-6. `risk_event` — 위험 이벤트 + 알림 (권장)

| 컬럼 | 타입 | 비고 | 예시 |
|---|---|---|---|
| `id` | BIGINT | PK, AUTO_INCREMENT | `1` |
| `elder_id` | BIGINT | FK → elder.id, NOT NULL | `1` |
| `type` | VARCHAR(20) | NOT NULL. Spring 룰 분류 | `"consecutive_no"` |
| `category` | VARCHAR(50) | NOT NULL. 위험 카테고리 | `"식사"` |
| `details` | JSON | NOT NULL. type별 다른 구조 | `{"days": 3, "missing_dates": ["2026-05-17","..."]}` |
| `ai_message` | TEXT | NOT NULL. AI 응답 `message` | `"김순자 어르신께서 최근 3일간 식사를..."` |
| `severity` | VARCHAR(10) | NOT NULL. AI 응답 `severity` | `"warning"` |
| `created_at` | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | `2026-05-20 09:20:00` |

**제약**:

- `type` ENUM: `consecutive_no` / `frequency` / `immediate`
- `severity` ENUM: `info` / `warning`
- `INDEX (elder_id, created_at)`

**`details` JSON 구조 (type별)**:

| type | details 구조 |
|---|---|
| `consecutive_no` | `{ "days": int, "missing_dates": ["YYYY-MM-DD", ...] }` |
| `frequency` | `{ "count": int, "period": "7d" }` |
| `immediate` | `{ "trigger_response": "통증=네" }` |

---

### 2-7. `weekly_report_result` — 주간 리포트 결과 (권장)

| 컬럼 | 타입 | 비고 | 예시 |
|---|---|---|---|
| `id` | BIGINT | PK, AUTO_INCREMENT | `1` |
| `elder_id` | BIGINT | FK → elder.id, NOT NULL | `1` |
| `start_date` | DATE | NOT NULL | `"2026-05-14"` |
| `end_date` | DATE | NOT NULL | `"2026-05-20"` |
| `report` | TEXT | NOT NULL. AI 응답 `report` | `"김순자 어르신의 한 주는..."` |
| `stats` | JSON | NOT NULL. AI 응답 `stats` | `{"date_range":{...}, "categories":[...], "by_category":{...}}` |
| `patterns` | JSON | NOT NULL. AI 응답 `patterns[]` | `[{"category":"식사","observation":"...","severity":"warning","evidence_dates":[...]}]` |
| `created_at` | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | `2026-05-20 23:30:00` |

**제약**:

- `UNIQUE (elder_id, start_date, end_date)`

---

## 3. ERD (간단)

```
┌───────────┐
│   elder   │
│ id        │
│ name      │
└─────┬─────┘
      │
      ├──────────────────┬──────────────────────┬─────────────────────┐
      ▼                  ▼                      ▼                     ▼
┌─────────────┐  ┌────────────────────┐  ┌──────────────────┐  ┌──────────────┐
│ checklist_  │  │ daily_response     │  │ daily_summary_   │  │ risk_event   │
│ question    │  │ elder_id, date,    │  │ result           │  │              │
│ key, ...    │  │ question_key,      │  │ elder_id, date   │  └──────────────┘
└─────────────┘  │ answer             │  └──────────────────┘
                 └────────────────────┘
                                          ┌────────────────────────┐
                                          │ transformed_question_  │
                                          │ cache (옵션)            │
                                          │ elder_id, date, key    │
                                          └────────────────────────┘
                                          ┌──────────────────────┐
                                          │ weekly_report_result │
                                          │ elder_id,            │
                                          │ start_date, end_date │
                                          └──────────────────────┘
```

---

## 4. API별 데이터 흐름 매핑

### 4-1. `POST /ai/transform-questions`

**Spring DB 조회**:

- `elder.name`
- `checklist_question` (`is_active=TRUE` 인 질문들)
- `daily_response` (최근 3일치, `elder_id, date`로 묶어 일자별 `{question_key: answer}` 변환)

**AI 호출 페이로드 예시**:

```json
{
  "elder_profile": { "name": "김순자" },
  "recent_responses": [
    { "date": "2026-05-19", "responses": { "식사": "예", "기분": "외로움" } }
  ],
  "questions": [
    { "key": "meal", "original": "오늘 식사 하셨나요?", "response_type": "yes_no" }
  ]
}
```

**AI 응답 저장**:

- `transformed_question_cache` (UPSERT)

---

### 4-2. `POST /ai/risk-message`

**Spring DB 조회**:

- `elder.name`
- Spring 룰 엔진이 `daily_response`를 보고 위험 감지 → `type/category/details` 생성

**AI 호출 페이로드 예시**:

```json
{
  "elder_profile": { "name": "김순자" },
  "risk_info": {
    "type": "consecutive_no",
    "category": "식사",
    "details": { "days": 3, "missing_dates": ["2026-05-17","2026-05-18","2026-05-19"] }
  }
}
```

**AI 응답 저장**:

- `risk_event` (룰 결과 + AI 응답을 한 행으로)

---

### 4-3. `POST /ai/daily-summary`

**Spring DB 조회**:

- `elder.name`
- `daily_response` (오늘 하루치)

**AI 호출 페이로드 예시**:

```json
{
  "elder_profile": { "name": "김순자" },
  "daily_response": {
    "date": "2026-05-20",
    "responses": { "식사": "예", "기분": "그저그래요", "수면": "보통" }
  }
}
```

**AI 응답 저장**:

- `daily_summary_result` (UPSERT)

---

### 4-4. `POST /ai/weekly-report`

**Spring DB 조회**:

- `elder.name`
- `daily_response` (최근 7일치)

**AI 호출 페이로드 예시**:

```json
{
  "elder_profile": { "name": "김순자" },
  "start_date": "2026-05-14",
  "end_date": "2026-05-20",
  "weekly_responses": [
    { "date": "2026-05-14", "responses": { "식사": "예", "기분": "보통" } }
  ]
}
```

**AI 응답 저장**:

- `weekly_report_result` (UPSERT)

---

## 5. AI Request 필드 ↔ Spring DB 컬럼 매핑

| AI Request 필드 | Spring DB 출처 |
|---|---|
| `elder_profile.name` | `elder.name` |
| `questions[].key` | `checklist_question.key` |
| `questions[].original` | `checklist_question.original` |
| `questions[].response_type` | `checklist_question.response_type` |
| `recent_responses[].date` | `daily_response.date` |
| `recent_responses[].responses` | `daily_response.{question_key: answer, ...}` 그룹화 |
| `risk_info.type` | Spring 룰 엔진 산출 |
| `risk_info.category` | Spring 룰 엔진 산출 |
| `risk_info.details` | Spring 룰 엔진 산출 |
| `daily_response.date / responses` | `daily_response` 그룹화 (오늘) |
| `weekly_responses[]` | `daily_response` 그룹화 (7일치) |
| `start_date / end_date` | Spring 기간 계산 |

## 6. AI Response 필드 ↔ Spring DB 저장 위치

| AI Response 필드 | Spring DB 저장 |
|---|---|
| `transformed_questions[].transformed` | `transformed_question_cache.transformed` |
| `message` (risk) | `risk_event.ai_message` |
| `severity` (risk) | `risk_event.severity` |
| `summary` (daily) | `daily_summary_result.summary` |
| `highlights` (daily) | `daily_summary_result.highlights` |
| `report` (weekly) | `weekly_report_result.report` |
| `stats` (weekly) | `weekly_report_result.stats` |
| `patterns` (weekly) | `weekly_report_result.patterns` |

---

## 7. 합의 확인 사항 (3가지만)

| # | 항목 | 제안 (AI 측) | Spring 답변 |
|---|---|---|---|
| 1 | `daily_response.responses` dict key 언어 | 한글 카테고리 (`"식사"`) | ? |
| 2 | `risk_info.details` 구조 | 위 표 (`consecutive_no/frequency/immediate` 별) | ? |
| 3 | `questions[].key` 발급 규칙 | Spring이 자유롭게 영문 slug 권장 (`meal/sleep/mood`) | ? |

→ 이 3개만 답 주시면 연동 시작 가능.
