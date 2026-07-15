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

Sample/Order 엔티티의 필드 정의, 타입, 검증 규칙, JSON 저장 포맷은 **[modules/SCHEMA.md](modules/SCHEMA.md)** 에서 단일 정의(Single Source of Truth)로 관리한다. 4개 서브모듈 모두 이 문서의 필드 정의를 공유하며, 필드 변경 시 코드보다 `modules/SCHEMA.md`를 먼저 수정한다.

### Sample (시료) — 요약
`id`, `name`, `avgProductionTime`(min/ea), `yield`(0~1), `stock`. 상세: [modules/SCHEMA.md §1](modules/SCHEMA.md#1-sample-시료)

### Order (주문) — 요약
`orderId`, `sampleId`, `customerName`, `quantity`, `status`, `createdAt`. 상세: [modules/SCHEMA.md §2](modules/SCHEMA.md#2-order-주문)

### 주문 상태 전이

| 상태 | 의미 |
|---|---|
| `RESERVED` | 주문 접수 (초기 상태) |
| `REJECTED` | 주문 거절 — 정상 흐름 밖 종료 상태, 모니터링 집계 제외 |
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
2. **시료 주문**: 시료 ID·고객명·수량 입력 → `RESERVED` 주문 생성
3. **주문 승인/거절**: `RESERVED` 목록 조회 → 승인 시 재고 확인 후 `CONFIRMED`/`PRODUCING` 자동 분기, 거절 시 `REJECTED`
4. **모니터링**: 상태별 주문 수 집계(`REJECTED` 제외), 시료별 재고 현황(여유/부족/고갈)
5. **생산 라인 조회**: 현재 생산 중 작업 정보, FIFO 대기 큐 목록
6. **출고 처리**: `CONFIRMED` 주문 중 선택 출고 → `RELEASE`

메인 화면은 등록 시료 수, 총 재고, 전체 주문 수, 생산라인 대기 건수를 요약 표시한다. 화면 레이아웃은 자유.

## 5. 서브모듈 구성

이 저장소는 미션1(PoC)에서 각 Repository로 제출된 4개 컴포넌트를 통합하며, 모두 `modules/` 하위에 모아 관리한다. 각 서브모듈의 상세 구현 스펙은 해당 디렉토리의 `PRD.md`를 따른다.

| 디렉토리 | 역할 요약 |
|---|---|
| `modules/console-mvc/` | 콘솔 UI의 MVC 골격 — Model/View/Controller 구조로 메인 메뉴 6개 기능의 화면 흐름을 담당 |
| `modules/data-persistence/` | Sample/Order 데이터를 JSON 파일로 영속화하는 Repository 계층, CRUD 제공 |
| `modules/data-monitor/` | 영속화된 데이터를 실시간으로 조회하는 독립 콘솔 관리자 도구 |
| `modules/dummy-data-generator/` | 테스트용 Sample/Order 더미 데이터를 생성해 저장소에 주입하는 독립 도구 |

각 서브모듈은 [modules/SCHEMA.md](modules/SCHEMA.md)에 정의된 Sample/Order 스키마와 저장 포맷을 공통 계약으로 따른다. `data-persistence`는 이 스키마를 실제로 구현하는 서브모듈이며, 스키마 자체의 정의와 변경 절차는 `data-persistence` 코드가 아닌 `modules/SCHEMA.md`가 원천이다.

## 6. 비기능 요구사항 / 평가 주안점

1. `CLAUDE.md`, `PRD.md` 등 문서 관리
2. Harness(에이전틱 개발 환경) 도입
3. Test 작성
4. Clean Code 원칙 준수 (역할 분리, 작은 함수/클래스, 의미있는 네이밍)
5. 의미 단위의 Commit 이력 관리
