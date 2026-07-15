# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 문서 구조

이 저장소의 상세 문서는 `docs/` 하위에 있다. `CLAUDE.md`만 자동 로드되는 특수 파일이라 루트에 유지하고, 나머지는 아래처럼 가져온다.

- @docs/PRD.md — 제품 요구사항 (도메인 모델, 기능 명세, 서브모듈 구성)
- @docs/SCHEMA.md — Sample/Order 공유 데이터 스키마 (Single Source of Truth)
- @docs/HARNESS.md — 에이전틱 개발 오케스트레이션 (에이전트 역할·실행 순서)
- @docs/DECISIONS.md — 개발 결정 기록 (사람 파트너 개입이 필요했던 이슈와 결정 내용)
- @docs/STEPS.md — 통합 프로젝트(루트) 구현 단계별 목표와 확인 체크리스트 (서브모듈에는 없음, 루트 전용)

## 프로젝트 개요

"반도체 시료 생산주문관리 시스템" — 가상의 반도체 회사 S-Semi의 시료(Sample) 생산/주문/재고를 콘솔 기반으로 관리하는 toy project. Clean Code 구현 연습을 목적으로 하며, PRD는 `[CRA_AI] Day3_개인과제_반도체시료관리_r1 2.pdf` 를 기준으로 한다. 구현 언어는 **Python**(루트 및 4개 서브모듈 전체 공통)이다.

이 저장소(`SampleOrderSystem-YongjinLee-22038808`)는 **미션2: 프로젝트 개발**의 최종 결과물이다. 아래 4개 서브모듈은 각각 **미션1: PoC 개발**에서 별도 Repository로 제출된 것을 포함한 것으로, 이 시스템이 최종적으로 통합해야 할 컴포넌트다. 관리 편의를 위해 `modules/` 디렉토리 하위에 kebab-case 이름으로 모아둔다.

| 디렉토리 | PoC 항목 | 최소 요구사항 |
|---|---|---|
| `modules/console-mvc/` | MVC 스켈레톤 | Model / View / Controller 패키지 구조와 역할 분리가 명확할 것. 이후 모든 화면·메뉴는 이 구조를 따른다. |
| `modules/data-persistence/` | 데이터 영속성 | 앱 재실행 후에도 데이터 유지(JSON). Sample, Order 엔티티에 대한 CRUD를 제공. |
| `modules/data-monitor/` | 데이터 모니터링 Tool | 저장된 데이터(시료/주문) 현재 상태를 콘솔에서 실시간 조회하는 관리자 도구. |
| `modules/dummy-data-generator/` | Dummy 데이터 생성 Tool | 테스트용 더미 Sample/Order 데이터를 생성해 연결된 저장소에 추가. |

### 공유 데이터 스키마

Sample/Order 엔티티 필드는 4개 서브모듈이 공통으로 참조하므로 **[docs/SCHEMA.md](docs/SCHEMA.md)** 를 단일 정의로 유지한다. 필드를 추가/변경/삭제할 때는:
1. 코드보다 `docs/SCHEMA.md`를 먼저 수정한다.
2. `data-persistence`(저장 포맷 구현체)부터 반영한다.
3. `console-mvc`, `data-monitor`, `dummy-data-generator`에 순서 상관없이 반영한다.
4. 루트 `docs/PRD.md`의 "도메인 모델" 절이 이 문서를 요약 인용하므로 함께 갱신한다.
5. `docs-checker` 에이전트가 전체 저장소 문서 간 일관성을 검사·전파한다 (상세: [docs/HARNESS.md](docs/HARNESS.md)).

## 도메인 규칙 (기능 명세 핵심)

### 역할 흐름
고객(시료 요청, 이메일) → 주문 담당자(주문서 작성/승인·거절 요청) → 생산 담당자(승인/거절, 생산)

### 주문 상태(Order Status) 및 전이

| 상태 | 의미 |
|---|---|
| `RESERVED` | 주문 접수 (초기 상태) |
| `REJECTED` | 주문 거절 — 정상 흐름 밖의 종료 상태, **모니터링 집계에서 제외** |
| `PRODUCING` | 승인 완료, 재고 부족으로 생산 중 |
| `CONFIRMED` | 승인 완료, 출고 대기 중 |
| `RELEASE` | 출고 완료 |

전이 규칙:
- `RESERVED` → (승인, 재고 충분) → `CONFIRMED`
- `RESERVED` → (승인, 재고 부족) → `PRODUCING` (생산 라인 큐에 자동 등록)
- `RESERVED` → (거절) → `REJECTED`
- `PRODUCING` → (생산 완료) → `CONFIRMED`
- `CONFIRMED` → (출고 처리) → `RELEASE`

### 생산 계산 공식
- 실 생산량 = `ceil(부족분 / 수율)`
- 총 생산 시간 = `평균 생산시간 * 실 생산량`
- 생산 큐 스케줄링 전략: **FIFO**
- 생산 라인은 1개 라인이 시료를 1개씩 순차 생산 (주문 들어온 시료에 대해서만 생산)

### 재고 상태 분류 (모니터링)
- 여유: 주문 대비 재고 충분
- 부족: 주문 대비 재고 수량 부족
- 고갈: 재고 수량이 0

## 메인 시스템 최소 요구사항 (콘솔 UI)

메인 메뉴는 아래 5개 기능 + 요약 정보(등록 시료 수, 총 재고, 전체 주문 수, 생산라인 대기)를 제공해야 한다. 화면 레이아웃은 자유, 아래는 각 메뉴의 최소 기능 요건이다.

1. **시료 관리**: 시료 등록(ID, 이름, 평균 생산시간, 수율), 시료 조회(현재 재고 포함), 이름 기반 검색
2. **시료 주문**: 시료 ID/고객명/수량 입력 → `RESERVED` 주문 생성
3. **주문 승인/거절**: `RESERVED` 목록 조회 → 승인 시 재고 확인 후 `CONFIRMED`/`PRODUCING` 자동 분기, 거절 시 `REJECTED`
4. **모니터링**: 상태별 주문 수 집계(`REJECTED` 제외), 시료별 재고 현황 및 여유/부족/고갈 상태 표기
5. **생산 라인 조회**: 현재 생산 중인 작업 정보, FIFO 대기 큐 목록
6. **출고 처리**: `CONFIRMED` 주문 목록에서 선택 출고 → `RELEASE`

## 커밋 메시지 컨벤션

모든 커밋 메시지는 아래 두 접두사 중 하나로 시작한다. 이 규칙은 루트 저장소(`SampleOrderSystem-YongjinLee-22038808`)와 `modules/` 하위 4개 서브모듈 저장소(`console-mvc`, `data-persistence`, `data-monitor`, `dummy-data-generator`) 전체에 동일하게 적용한다.

| 접두사 | 대상 |
|---|---|
| `[PLAN]` | 계획/설계 내용 — `CLAUDE.md`, `docs/PRD.md`, `docs/SCHEMA.md`, `docs/HARNESS.md` 등 문서 작성·수정, 요구사항 정리, 설계 결정 |
| `[ACTION]` | 실제 구현 내용 — 코드 작성/수정/리팩터링, 테스트 작성, 버그 수정 등 실행 가능한 변경 |

예: `[PLAN] Sample/Order 공통 스키마 문서 추가`, `[ACTION] SampleRepository CRUD 구현`

## 개발 시 주안점 (평가 기준)

1. `CLAUDE.md`, `docs/PRD.md` 등 문서 관리
2. Harness(에이전틱 개발 환경) 도입 — 상세: [docs/HARNESS.md](docs/HARNESS.md)
3. Test 작성
4. Clean Code 원칙 준수 (역할 분리, 작은 함수/클래스, 의미있는 네이밍)
5. 의미 단위의 Commit 이력 관리

## 참고

- 평균 생산시간 단위: `min/ea`
- 시료 ID 형식 예: `S-001`
- 주문번호 형식 예: `ORD-YYYYMMDD-NNNN`
