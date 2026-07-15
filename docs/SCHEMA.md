# 공통 데이터 스키마 (Sample / Order)

이 문서는 `modules/` 하위 4개 서브모듈(`console-mvc`, `data-persistence`, `data-monitor`, `dummy-data-generator`)이 공유하는 **Sample/Order 데이터 스키마의 단일 정의(Single Source of Truth)** 다.

스키마는 `data-persistence`가 저장 포맷으로 구현하고, 나머지 서브모듈은 이 문서를 기준으로 필드를 참조한다. **필드를 추가/변경/삭제할 때는 각 서브모듈 코드를 고치기 전에 반드시 이 문서를 먼저 수정한다.**

## 1. Sample (시료)

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `id` | string | Y | 시료 ID. 형식 `S-NNN` (예: `S-001`). 고유값, 변경 불가 |
| `name` | string | Y | 시료명 |
| `avgProductionTime` | number | Y | 평균 생산시간, 단위 `min/ea`. 0보다 커야 함 |
| `yield` | number | Y | 수율. `0 < yield ≤ 1` |
| `stock` | number | Y | 현재 재고 수량. 0 이상 정수 |

```json
{
  "id": "S-001",
  "name": "실리콘 웨이퍼-8인치",
  "avgProductionTime": 0.5,
  "yield": 0.92,
  "stock": 480
}
```

## 2. Order (주문)

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `orderId` | string | Y | 주문번호. 형식 `ORD-YYYYMMDD-NNNN` (예: `ORD-20260416-0043`). 고유값 |
| `sampleId` | string | Y | 주문 대상 시료 ID. 반드시 존재하는 Sample.`id`를 참조 (참조 무결성 필수). **검증 주체는 서브모듈이 아니라 메인 프로젝트 통합 계층** — 서브모듈은 비어있지 않은지 등 최소한의 형식 검증만 수행한다 (결정 근거: [DECISIONS.md](DECISIONS.md)) |
| `customerName` | string | Y | 고객명 |
| `quantity` | number | Y | 주문 수량. 1 이상 정수 |
| `status` | string (enum) | Y | 주문 상태. 아래 §3 참조 |
| `createdAt` | string (ISO 8601) | Y | 주문 접수 시각 |

```json
{
  "orderId": "ORD-20260416-0043",
  "sampleId": "S-003",
  "customerName": "삼성전자 파운드리",
  "quantity": 200,
  "status": "RESERVED",
  "createdAt": "2026-04-16T09:32:15"
}
```

## 3. Order.status Enum

| 값 | 의미 |
|---|---|
| `RESERVED` | 주문 접수 (초기 상태) |
| `REJECTED` | 주문 거절 — 정상 흐름 밖 종료 상태. `console-mvc` 메인 콘솔의 모니터링 메뉴 집계에서만 제외되며, `data-monitor` 관리자 도구는 포함한다 (결정 근거: [DECISIONS.md](DECISIONS.md)) |
| `PRODUCING` | 승인 완료, 재고 부족으로 생산 중 |
| `CONFIRMED` | 승인 완료, 출고 대기 중 |
| `RELEASE` | 출고 완료 |

전이 규칙(상세 도메인 로직은 [PRD.md](PRD.md) §3 참조):
`RESERVED` → `CONFIRMED` / `PRODUCING` / `REJECTED` → (`PRODUCING` → `CONFIRMED`) → `RELEASE`

이 enum에 값을 추가/변경하면 `console-mvc`(승인·거절, 출고 메뉴), `data-monitor`(상태별 집계), `dummy-data-generator`(상태 분포 생성) 3곳 모두 영향을 받으므로 반드시 함께 검토한다.

## 4. 저장 포맷 (data-persistence 구현 계약)

- 파일: `data/samples.json` (Sample 배열), `data/orders.json` (Order 배열)
- 각 파일은 JSON 배열 하나만 담는다. 최상위가 객체가 아님.
- 파일이 없으면 빈 배열 `[]`로 취급/생성.
- 다른 서브모듈은 이 파일을 직접 파싱하지 않고 `data-persistence`가 제공하는 Repository 인터페이스로만 접근한다(상세: [../modules/data-persistence/docs/PRD.md](../modules/data-persistence/docs/PRD.md)).

## 5. 스키마 변경 절차

1. 이 문서(`docs/SCHEMA.md`)를 먼저 수정하고, 변경 사유와 영향 범위를 기록한다.
2. `data-persistence`에 필드/검증 로직을 먼저 반영한다 (저장 포맷의 원천이므로 최우선).
3. 영향받는 나머지 서브모듈(`console-mvc`, `data-monitor`, `dummy-data-generator`)을 순서 상관없이 반영한다.
4. 기존에 저장된 JSON 파일이 있다면 필드 추가 시 기본값 처리, 필드 삭제 시 무시 처리 등 마이그레이션 방식을 이 문서에 명시한다.
5. 루트 [PRD.md](PRD.md)의 "도메인 모델" 절은 이 문서를 요약 인용하므로, 필드 변경 시 함께 갱신한다.
6. `docs-checker` 에이전트가 이 문서 변경을 감지하면 루트 `PRD.md`와 4개 서브모듈 `docs/PRD.md`의 스키마 참조 구문을 함께 갱신하는지 확인한다.
