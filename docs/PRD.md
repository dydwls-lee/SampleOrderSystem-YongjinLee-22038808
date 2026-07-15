# PRD — 반도체 시료 생산주문관리 시스템

## 1. 배경

가상의 반도체 회사 S-Semi는 연구소·팹리스·대학 연구실 등 고객에게 반도체 시료(Sample)를 생산·납품한다. 주문이 들어오면 웨이퍼 공정 설비를 통해 제작되고 검수 후 출고된다.

주문량 급증 이후 엑셀·메모장 기반 관리로 인해 주문 처리 여부 확인 불가, 공정 완료 시점 파악 불가, 불필요한 중복 생산 등의 문제가 발생했다. 이를 해결하기 위해 콘솔 기반 "반도체 시료 생산주문관리 시스템"을 개발한다.

## 2. 액터 및 흐름

| 액터 | 역할 |
|---|---|
| 고객 | 필요한 시료를 이메일로 요청 (시스템 외부) |
| 주문 담당자 | 고객 요청에 맞게 주문서 작성(시료 예약), 출고 처리 |
| 생산 담당자 | 개발 시료 등록, 주문 수신 후 승인/거절, 생산 관리 |

```
고객 --(시료 요청)--> 주문 담당자 --(주문서 전달)--> 생산 담당자
                 <---------(승인/거절)-------------------
```

실제 콘솔 시스템은 담당자 구분 없이 하나의 메인 메뉴에서 모든 기능(시료 관리, 주문, 승인/거절, 모니터링, 생산라인, 출고)을 제공한다.

## 3. 도메인 모델

Sample/Order 엔티티의 필드 정의, 타입, 검증 규칙, JSON 저장 포맷은 **[SCHEMA.md](SCHEMA.md)** 에서 단일 정의(Single Source of Truth)로 관리한다. 4개 서브모듈 모두 이 문서의 필드 정의를 공유하며, 필드 변경 시 코드보다 `docs/SCHEMA.md`를 먼저 수정한다.

### Sample (시료) — 요약
`id`, `name`, `avgProductionTime`(min/ea), `yield`(0~1), `stock`. 상세: [SCHEMA.md §1](SCHEMA.md#1-sample-시료)

### Order (주문) — 요약
`orderId`, `sampleId`, `customerName`, `quantity`, `status`, `createdAt`. 상세: [SCHEMA.md §2](SCHEMA.md#2-order-주문)

### 주문 상태 전이

| 상태 | 의미 |
|---|---|
| `RESERVED` | 주문 접수 (초기 상태) |
| `REJECTED` | 주문 거절 — 정상 흐름 밖 종료 상태, **console-mvc 메인 콘솔의 모니터링 메뉴 집계에서만 제외**(별도 관리자 도구인 `data-monitor`는 포함 — 결정 근거: [DECISIONS.md](DECISIONS.md)) |
| `PRODUCING` | 승인 완료, 재고 부족으로 생산 중 |
| `CONFIRMED` | 승인 완료, 출고 대기 중 |
| `RELEASE` | 출고 완료 |

전이 규칙:
- `RESERVED` → (승인, 재고 충분) → `CONFIRMED`
- `RESERVED` → (승인, 재고 부족) → `PRODUCING` (생산 큐 자동 등록)
- `RESERVED` → (거절) → `REJECTED`
- `PRODUCING` → (생산 완료) → `CONFIRMED`
- `CONFIRMED` → (출고 처리) → `RELEASE`

### 생산 계산
- 부족분 = 주문 수량 − 현재 재고
- 실 생산량 = `ceil(부족분 / 수율)`
- 총 생산 시간 = `평균 생산시간 × 실 생산량`
- 생산 큐 스케줄링: FIFO, 단일 생산 라인이 시료를 1개씩 순차 생산

### 재고 상태 분류 (모니터링)
- 여유: 주문 대비 재고 충분
- 부족: 주문 대비 재고 수량 부족
- 고갈: 재고 수량 0

## 4. 기능 요구사항 (메인 콘솔 메뉴)

1. **시료 관리**: 시료 등록 / 전체 조회(재고 포함) / 이름 검색
2. **시료 주문**: 시료 ID·고객명·수량 입력 → `RESERVED` 주문 생성. 추가로 **전체 주문 조회**(추가 기능, 결정 근거: [DECISIONS.md](DECISIONS.md)) 제공 — 상태 구분 없이 전체 주문 이력을 조회하며 `REJECTED`도 포함한다. 별도 메뉴가 아니라 이 "시료 주문" 메뉴의 하위 옵션이다. 4번 "모니터링" 메뉴의 REJECTED 제외 규칙은 상태별 집계에만 적용되고 이 하위 옵션(개별 주문 목록 열람)에는 적용되지 않는다.
3. **주문 승인/거절**: `RESERVED` 목록 조회 → 승인 시 재고 확인 후 `CONFIRMED`/`PRODUCING` 자동 분기, 거절 시 `REJECTED`
4. **모니터링**: 상태별 주문 수 집계(`REJECTED` 제외 — 이 메인 콘솔 메뉴에 한정된 규칙, 별도 도구인 `data-monitor`는 REJECTED 포함), 시료별 재고 현황(여유/부족/고갈)
5. **생산 라인 조회**: 현재 생산 중 작업 정보, FIFO 대기 큐 목록
6. **출고 처리**: `CONFIRMED` 주문 중 선택 출고 → `RELEASE`

메인 화면은 등록 시료 수, 총 재고, 전체 주문 수, 생산라인 대기 건수를 요약 표시한다. 화면 레이아웃은 자유.

## 5. 서브모듈 구성

이 저장소는 미션1(PoC)에서 각 Repository로 제출된 4개 컴포넌트를 통합하며, 모두 `modules/` 하위에 모아 관리한다. 각 서브모듈의 상세 구현 스펙은 해당 디렉토리의 `docs/PRD.md`를 따른다.

| 디렉토리 | 역할 요약 |
|---|---|
| `modules/console-mvc/` | 콘솔 UI의 MVC 골격 — Model/View/Controller 구조로 메인 메뉴 6개 기능의 화면 흐름을 담당 |
| `modules/data-persistence/` | Sample/Order 데이터를 JSON 파일로 영속화하는 Repository 계층, CRUD 제공 |
| `modules/data-monitor/` | 영속화된 데이터를 실시간으로 조회하는 독립 콘솔 관리자 도구 |
| `modules/dummy-data-generator/` | 테스트용 Sample/Order 더미 데이터를 생성해 저장소에 주입하는 독립 도구 |

각 서브모듈은 [SCHEMA.md](SCHEMA.md)에 정의된 Sample/Order 스키마와 저장 포맷을 공통 계약으로 따른다. `data-persistence`는 이 스키마를 실제로 구현하는 서브모듈이며, 스키마 자체의 정의와 변경 절차는 `data-persistence` 코드가 아닌 `docs/SCHEMA.md`가 원천이다.

## 6. 비기능 요구사항 / 평가 주안점

1. `CLAUDE.md`, `PRD.md` 등 문서 관리
2. Harness(에이전틱 개발 환경) 도입
3. Test 작성
4. Clean Code 원칙 준수 (역할 분리, 작은 함수/클래스, 의미있는 네이밍)
5. 의미 단위의 Commit 이력 관리

## 7. 메인 프로젝트(통합 계층) 전용 책임

서브모듈 4개는 원칙적으로 **passive**하게 동작한다 — 각자 자신의 PRD 범위 안에서 최소한의 형식/타입 검증만 수행하고, 여러 모듈에 걸친 조율이 필요한 판단은 서브모듈이 스스로 내리지 않는다. 아래 항목은 서브모듈이 아니라 이 루트 저장소(통합 계층, 실질적으로 `integration-builder`가 구현)가 담당한다. 결정 근거: [DECISIONS.md](DECISIONS.md).

1. **생산 완료 처리 (`PRODUCING` → `CONFIRMED`)**: `console-mvc`의 도메인 모델은 이 전이를 지원하지만(예: `Order.transition_to`), 이를 실제로 트리거하는 메뉴/액션은 어떤 서브모듈에도 없다. **결정: 자동 전이.** 통합 계층이 생산 큐의 현재(front) 작업에 대해 생산 시작 시각을 기록해두고, 사용자가 앱과 상호작용할 때마다(메인 메뉴 진입, 생산라인 조회 등) 경과 시간이 `ProductionJob.total_time`(분) 이상이면 자동으로 완료 처리한다 — 완료 시 `sample.stock`에 `actual_quantity`를 더하고 해당 주문의 `quantity`만큼 다시 차감한 뒤(초과 생산분은 재고로 남음) 주문을 `CONFIRMED`로 전이한다. 서브모듈에는 백그라운드 프로세스/스레드가 없으므로 "자동"은 상호작용 시점 기준 폴링으로 구현한다.
2. **Order.sampleId 참조 무결성 최종 검증**: `docs/SCHEMA.md` §2가 요구하는 "참조 무결성"의 실제 검증(주문 생성 시 sampleId가 존재하는 Sample을 가리키는지 거부/허용 판단)은 `data-persistence`나 `console-mvc` 개별 모듈이 아니라 통합 계층이 수행한다. 서브모듈은 그 외의 최소한의 자체 형식 검증(예: 값이 비어있지 않은지)만 유지한다. **결정: 구현 위치.** 통합 계층에 별도의 "주문 생성 서비스" 계층을 새로 만들어 그 안에서 검증한다(`console-mvc`의 Controller를 감싸는 wrapper 방식이 아님).
3. **data-persistence 저장 경로 고정**: `data-persistence`의 `SampleRepository`/`OrderRepository` 기본 경로(`data/samples.json`, `data/orders.json`)는 현재 작업 디렉토리(CWD) 상대경로다. 여러 모듈이 서로 다른 CWD에서 실행되며 데이터가 갈라지는 것을 막기 위해, 통합 계층이 절대경로 또는 저장소 루트 기준 고정 경로로 각 Repository를 명시적으로 wiring한다. **결정: 이 저장소(루트) 내부의 고정 경로로 하드코딩** (환경변수/설정파일 방식 아님) — 예: 루트 저장소의 `data/` 디렉토리를 저장소 위치 기준 절대경로로 계산.
4. **모듈 결합 방식**: 4개 서브모듈은 각각 독립 git 저장소이자 독립 Python 패키지다. **결정**: `PYTHONPATH` 방식으로 각 모듈의 소스 루트를 참조(패키지 설치/코드 복사 없음)하되, 통합 계층은 각 모듈이 이미 공개한 Interface에 해당하는 클래스만 사용한다 — `data-persistence`는 `SampleRepository`/`OrderRepository`, `console-mvc`는 `model.repository.SampleRepository`/`OrderRepository`(추상 인터페이스)와 Controller들. `console-mvc`의 인터페이스와 `data-persistence`의 실제 구현은 메서드 시그니처가 다르므로(예: `add` vs `save`, enum 상태 vs 문자열 상태), 통합 계층에 어댑터 클래스를 두어 연결한다(서브모듈 코드 수정 없음).

## 8. Harness (에이전틱 개발 오케스트레이션)

이 프로젝트는 여러 서브에이전트가 협업하여 개발한다. 오케스트레이션 구조, 에이전트별 역할, 실행 순서는 **[HARNESS.md](HARNESS.md)** 를 따른다.
