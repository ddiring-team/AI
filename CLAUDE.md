# 띠링 : 노인 케어 및 정서 지원 서비스

## 1. 프로젝트 개요
- 띠링 : 노인 케어 및 정서 지원 서비스(커스텀 체크리스트)
- 띠링 프로젝트의 AI 폴더(fastapi + langchain + langgraph) 입니다.

### 주요 문서
- 요구사항 명세 : docs/ai-spec.md(필요 시 참조)
- 프로그램 구조 : docs/ai-architecture.md(필요 시 참조)


## 2. 기술 스택
- 언어 : python-3.11 slim (docker 가상 환경)
- 프레임워크 : fastapi, langchain, langgraph
- LLM : Claude (Anthropic API)
  - 어르신 질문 변환 / 위험 알림 / 일일 요약 : Haiku 4.5
  - 주간 리포트 : Sonnet 4.6
- 가상환경
  - docker 기반
  - docker-compose 사용
  - 라이브러리 버전 관리 : requirements.txt
- 폴더 구조 (간단)
  - .claude/ : harness engineering 위한 폴더 관리
  - .github/ : CI/CD 및 PR, issue template 관리
  - app/api : fastapi 코드 관리
    - v1/endpoints : 엔드포인트별 라우터 분리
  - app/chains : langchain 코드 관리 (LLM 팩토리 등)
  - app/agents : langgraph 코드 관리 (그래프별 1파일)
  - app/core : 설정/로깅 등 인프라
  - app/schemas : pydantic schema 정의
  - app/models : (현재 미사용 — Spring이 DB 담당)
  - app/db : (현재 미사용 — Spring이 DB 담당)
  - app/main.py : fastapi 시작점


## 3. 개발/운영
- 실행 명령어 :  ```docker-compose up -d```
- 로깅 정책 : print 금지, logging 표준 사용
- 추후 배포 예정:
  - .github/workflows 통해 CI/CD 관리
  - AWS 환경에 배포 예정
  - Github action -> EC2내 docker container 환경

## 4. 환경/제약 사항
- 환경 변수 위치 : .env, .env.example 참조

## 5. 작업 시 주의 사항
### 1. 코드변경
- 코드 변경 시 임의로 변경 절대 금지
  - 반드시 사용자의 확인 후 작업 시작
- 사용자의 코드 변경 요청 시 다음 양식을 참고하여 상황 정리 후 확인 뒤 코드 변경 진행
  - 양식
    1. 사용자 요청 요약
    2. 작업 예정 내용
    3. 예상 문제점 및 개선 방향
  - 대량의 작업 예상 시 사용자에게 로드맵을 리턴해주고, 작업을 태스크 별로 분리해서 안내해야 함
- 무단 리팩토링 금지
- 기능 및 관심사 분리를 위해 필요한 경우 파일 신규 생성 권장
  - layer Architecture에 따라 각 기능들 명확하게 분리 작업
  - 소프트웨어공학적으로 역할 분리
- git 관련 작업은 절대 하지 말 것

### 2. langchain 및 langgraph 작업
- 작업 시 반드시 공식 문서 참고하여 작업
  - langchain : https://docs.langchain.com/
  - langgraph : https://langchain-ai.github.io/langgraph/
