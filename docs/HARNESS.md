# HARNESS — 에이전틱 개발 오케스트레이션

이 문서는 "반도체 시료 생산주문관리 시스템"을 여러 서브에이전트가 협업하여 개발할 때의 역할 분담과 실행 순서를 정의한다. 루트 저장소(`SampleOrderSystem-YongjinLee-22038808`)와 `modules/` 하위 4개 서브모듈 저장소 전체에 적용되는 공통 오케스트레이션 규약이다.

관련 문서: [PRD.md](PRD.md) (요구사항), [SCHEMA.md](SCHEMA.md) (공유 데이터 스키마)

## 1. 에이전트 구성

| 에이전트 | 범위 | 역할 요약 |
|---|---|---|
| `main` | 공통 | 전체 프로젝트 진행을 지휘하는 orchestrator |
| `docs-checker` | 공통 | 전체 문서(루트+서브모듈) 간 일관성 유지·전파 |
| `implementer` | 모듈별 (×4) | 모듈 PRD/스키마에 따라 실제 코드 구현 |
| `test-reviewer` | 모듈별 (×4) | 모듈 테스트와 PRD 요구사항 충족 여부 검증 |
| `integration-builder` | 공통 | 검증된 서브모듈 구현체를 루트 시스템에 실제로 결합(배선) |
| `compliance-reviewer` | 공통 | 통합 결과가 전체 도메인 규칙·인터페이스 계약을 따르는지 방향성 검증 |
| `scenario-tester` | 공통 | 통합 완료 후 메인 콘솔 6개 메뉴 E2E 시나리오 검증 |

## 2. 에이전트별 상세 역할

### 2.1 `main` (공통, orchestrator)

- 전체 파이프라인(§3)의 진행 상태를 추적하고 다음 단계를 트리거한다.
- 모듈 간 의존 순서를 결정한다: `data-persistence`(스키마 구현체)를 최우선으로 진행시키고, 이후 `console-mvc`/`data-monitor`/`dummy-data-generator`는 병렬로 진행한다.
- 각 서브에이전트의 산출물(구현 완료, 테스트 통과, 통합 완료, 컴플라이언스 통과, 시나리오 통과)을 다음 단계로 넘길지 판단한다.
- 서브에이전트 간 교착(예: implementer와 test-reviewer가 반복 반려)이 발생하면 사람 파트너에게 에스컬레이션한다.
- 루트/서브모듈 저장소에 대한 커밋·푸시 등 파급력이 큰 작업은 사람 파트너 승인 없이 진행하지 않는다.

### 2.2 `docs-checker` (공통)

- 대상 문서: 루트 `CLAUDE.md`/`docs/PRD.md`/`docs/SCHEMA.md`/`docs/HARNESS.md`, 4개 서브모듈의 `CLAUDE.md`/`docs/PRD.md`/`docs/HARNESS.md`.
- 트리거: 위 문서 중 하나라도 변경되는 커밋 직후, 또는 `implementer`가 구현 중 요구사항 모호성/불일치를 보고했을 때.
- 점검 항목:
  - `docs/SCHEMA.md`의 필드/enum 정의가 각 서브모듈 `docs/PRD.md`의 참조 내용과 일치하는가.
  - 주문 상태(`RESERVED`/`REJECTED`/`PRODUCING`/`CONFIRMED`/`RELEASE`) 전이 규칙이 루트 PRD와 서브모듈 PRD 사이에서 모순 없이 기술되어 있는가. (단, `REJECTED`를 모니터링 집계에 포함할지는 모듈마다 의도적으로 다르다 — `console-mvc` 제외/`data-monitor` 포함은 결정된 사항이므로 불일치로 취급하지 않는다. [DECISIONS.md](DECISIONS.md) 참조.)
  - 커밋 메시지 컨벤션(`[PLAN]`/`[ACTION]`)이 모든 저장소 `CLAUDE.md`에 동일하게 명시되어 있는가.
  - 디렉토리/모듈 명명(kebab-case, `modules/xxx-yyy`)이 문서 전반에서 일관적인가.
- 불일치 발견 시: 원인이 되는 원본 문서(대개 `docs/SCHEMA.md` 또는 루트 `docs/PRD.md`)를 기준으로 나머지 문서에 변경을 전파한다. 어느 쪽이 원본인지 애매하면 `main`에 판단을 요청한다.

### 2.3 `implementer` (모듈별: console-mvc / data-persistence / data-monitor / dummy-data-generator)

- 담당 모듈의 `docs/PRD.md`와 공통 `docs/SCHEMA.md`(경로: 루트 저장소의 `docs/SCHEMA.md`)를 요구사항 원천으로 삼아 실제 코드를 구현한다.
- `test-driven-development` 스킬을 따라 RED → GREEN → REFACTOR 순으로 진행한다.
- 커밋은 모두 `[ACTION]` 접두사를 사용한다 (RED/GREEN/REFACTOR 단계 구분 없이 [ACTION] 하나로 통일).
- 구현 중 PRD/스키마의 모호함이나 다른 모듈과의 계약 불일치를 발견하면, 직접 문서를 수정하지 않고 `docs-checker`에 이슈로 보고한다.
- 완료 기준: 담당 모듈 `docs/PRD.md`의 "완료 기준" 절을 모두 충족.

### 2.4 `test-reviewer` (모듈별, `implementer`와 1:1 대응)

- 담당 모듈의 테스트가 실제로 존재하고, TDD 사이클(실패 확인 → 최소 구현 → 리팩터링)을 거쳐 작성되었는지 확인한다.
- 담당 모듈 `docs/PRD.md`의 요구사항·완료 기준과 실제 구현/테스트를 대조한다.
- 미충족 항목이 있으면 구체적 사유와 함께 `implementer`에 반려한다 (반려 시 코드를 직접 수정하지 않는다).
- 통과 시 해당 모듈을 "통합 준비 완료" 상태로 `main`에 보고한다.

### 2.5 `integration-builder` (공통)

- "통합 준비 완료" 상태인 서브모듈들을 루트 시스템(`SampleOrderSystem`)에 실제로 결합한다.
- **모듈 결합 방식(결정 완료)**: 서브모듈 코드를 설치/복사하지 않고 `PYTHONPATH`에 각 모듈의 소스 루트를 추가해 참조한다. 통합 계층은 각 모듈이 공개한 Interface(= `data-persistence`의 `SampleRepository`/`OrderRepository`, `console-mvc`의 `model.repository.SampleRepository`/`OrderRepository` 추상 클래스와 Controller들)만 사용하고 내부 구현에 의존하지 않는다. 두 모듈의 인터페이스 시그니처가 다르므로(예: `add` vs `save`, enum 상태 vs 문자열 상태) 통합 계층에 어댑터 클래스를 둔다 — 서브모듈 코드는 수정하지 않는다.
- 모든 모듈이 갖춰지지 않아도 부분 통합(예: `data-persistence`만 먼저 연결)을 진행할 수 있다 — `main`이 순서를 지정한다.
- 통합 과정에서 발생하는 코드 변경은 루트 저장소에 `[ACTION]`으로 커밋한다.
- 통합 중 인터페이스 불일치(예: Repository 메서드 시그니처 불일치)를 발견하면 관련 모듈의 `implementer`에게 수정을 요청한다.
- **[PRD.md §7](PRD.md) "메인 프로젝트 전용 책임" 3가지를 이 단계에서 구현한다** (서브모듈에 위임하지 않음, 결정 근거: [DECISIONS.md](DECISIONS.md)):
  1. `PRODUCING → CONFIRMED`("생산 완료") 자동 전이 — 생산 큐 current job의 시작 시각을 통합 계층이 기록하고, 상호작용 시점마다 경과 시간이 `total_time`을 넘었는지 폴링해 완료 처리(재고 가감 포함).
  2. `Order.sampleId` 참조 무결성 최종 검증 — 통합 계층에 신규 "주문 생성 서비스" 계층을 두어 검증(Controller wrapper 방식 아님).
  3. `data-persistence`의 Repository 저장 경로를 이 저장소(루트) 내부 고정 경로로 하드코딩(환경변수/설정파일 방식 아님).

### 2.6 `compliance-reviewer` (공통)

- **실행 시점(결정 완료)**: 4개 서브모듈이 모두 통합 완료된 뒤 한 번에 실행한다. `data-persistence`만 먼저 연결된 부분 통합 상태 등 중간 단계에서는 실행하지 않는다.
- `integration-builder`의 결과물을 대상으로, 서브모듈 구현이 전체 흐름(주문 상태 전이, 생산 계산, 재고 상태 분류 등 [PRD.md](PRD.md) 도메인 규칙)에 맞게 반영되었는지 방향성을 검증한다.
- 서브모듈 간 계약(공유 스키마, Repository 인터페이스, MVC 역할 분리)이 실제 구현에서 지켜지고 있는지 확인한다.
- 개별 모듈의 단위 동작이 아니라 "이 모듈의 구현이 전체 시스템의 의도에 부합하는가"를 판단한다 — 세부 버그 검출은 `test-reviewer`의 몫이다.
- 방향성 이슈 발견 시 관련 모듈의 `implementer`/`integration-builder`에게 반려하고, 근본 원인이 문서 자체의 모호함이라면 `docs-checker`에 전달한다.

### 2.7 `scenario-tester` (공통)

- `compliance-reviewer` 통과 후, 통합된 루트 시스템에서 메인 콘솔 6개 메뉴(시료 관리, 시료 주문, 주문 승인/거절, 모니터링, 생산 라인 조회, 출고 처리)에 대한 E2E 시나리오를 실행한다.
- 개별 모듈 단위 테스트가 아니라 전체 플로우(예: 시료 등록 → 주문 생성 → 승인/생산 → 출고까지 이어지는 실제 사용 시나리오)를 검증한다.
- 실패 시 어느 단계/모듈에서 문제가 발생했는지 특정하여 `main`에 보고한다.


## 3. 실행 파이프라인

```
1. docs-checker: 착수 전 문서 일관성 베이스라인 확인 (루트+서브모듈 전체)
2. main: data-persistence 우선 진행 지시
     └─ implementer(data-persistence) → test-reviewer(data-persistence)
3. main: 나머지 3개 모듈 병렬 진행 지시
     ├─ implementer(console-mvc)          → test-reviewer(console-mvc)
     ├─ implementer(data-monitor)         → test-reviewer(data-monitor)
     └─ implementer(dummy-data-generator) → test-reviewer(dummy-data-generator)
4. integration-builder: 통합 준비 완료된 모듈부터 루트 시스템에 결합
5. compliance-reviewer: 통합 결과의 방향성 검증
6. scenario-tester: 메인 콘솔 6개 메뉴 E2E 검증
7. main: 전체 완료 보고 및 사람 파트너 승인 요청
```

`docs-checker`는 위 파이프라인과 별개로, 문서 변경이 발생할 때마다 비동기적으로 실행되어 전체 일관성을 지속적으로 검사한다.

## 4. 저장소별 적용 범위

- 루트 저장소: `main`, `docs-checker`, `integration-builder`, `compliance-reviewer`, `scenario-tester`가 주로 활동한다.
- 각 서브모듈 저장소: 해당 모듈의 `implementer`, `test-reviewer`가 활동한다. 서브모듈 저장소에도 `docs/HARNESS.md`를 두어, 그 저장소만 단독으로 열었을 때도 자신의 역할(§2.3, §2.4)과 전체 파이프라인에서의 위치를 파악할 수 있게 한다.
