# 개발 결정 기록 (Decision Log)

이 문서는 개발 과정에서 사람 파트너(프로젝트 오너)의 판단이 필요했던 사항과 그 결정 내용을 시간순으로 기록한다. `docs-checker`/`main` 에이전트나 `test-reviewer`/`compliance-reviewer`가 발견한 이슈 중, 문서만으로 답이 정해지지 않아 사람이 개입해 결론을 낸 것들이 대상이다.

## 사용 방법

- 에이전트가 사람의 판단이 필요한 이슈를 발견하면 "대기 중" 섹션에 항목을 추가한다.
- 사람 파트너가 결정하면 "결정 완료" 섹션으로 옮기고 날짜·결정 내용·근거를 남긴다.
- 결정이 `docs/PRD.md`, `docs/SCHEMA.md` 등 다른 문서의 변경을 요구하면 해당 문서도 함께 갱신하고, 이 로그에 어떤 문서를 고쳤는지 남긴다.

---

## 대기 중 (Pending)

(현재 대기 중인 항목 없음)

---

## 결정 완료 (Resolved)

### [2026-07-15] console-mvc의 Sample id 형식(S-NNN) 미검증

- **배경**: Step 2-1(시료 관리 메뉴 통합) `compliance-reviewer`가 발견. `docs/SCHEMA.md`는 시료 ID 형식을 `S-NNN`으로 규정하고, `data-persistence`의 `Sample.__post_init__`는 이 정규식(`^S-\d{3,}$`)을 실제로 검증한다. 반면 `console-mvc`의 `Sample.__post_init__`(model/sample.py)은 id가 비어있지 않은지만 검사하고 형식(prefix/자릿수)은 검증하지 않는다. 통합 계층이 새로 만든 문제가 아니라 두 서브모듈 간 기존 검증 수준 불일치.
- **영향**: 현재는 `console-mvc`의 `OrderController`가 주문번호를 자동 생성하므로 실사용 흐름에서 잘못된 형식의 id가 들어갈 일은 거의 없지만, 사용자가 시료 등록 화면에서 임의의 id를 입력하면 `S-NNN` 형식이 아니어도 `console-mvc` 계층에서는 통과되고, 이후 `data-persistence`에 저장하려는 시점에 가서야(어댑터 경유) 거부될 것으로 예상됨(직접 확인은 안 함).
- **선택지**:
  - (A) 그대로 둔다 — `data-persistence`가 최종 저장 시점에 어차피 검증하므로 사용자에게는 (다소 늦은 시점이지만) 에러가 보인다.
  - (B) `console-mvc`의 `Sample.__post_init__`에도 동일한 정규식 검증을 추가해 두 모듈의 검증 수준을 맞춘다 (서브모듈 코드 수정 필요).
- **결정**: B
- **반영한 문서**: 이 로그 항목 자체(별도 PRD 문구 변경 불필요 — `docs/SCHEMA.md`가 이미 `S-NNN` 형식을 규정하고 있음).
- **반영한 코드**: `console-mvc`의 `model/sample.py`에 `data-persistence`와 동일한 정규식(`^S-\d{3,}$`)을 `Sample.__post_init__`에 추가(`[ACTION]` 커밋 진행). TDD로 구현(형식 오류 4종 + 정상 케이스 3종 추가), console-mvc 112개 테스트 모두 통과.

### [2026-07-15] 주문 승인 결과 화면에 실생산량/총생산시간(재고부족 분기) 미표시

- **배경**: Step 3 착수 전 원본 PDF(`[CRA_AI] Day3_개인과제_반도체시료관리_r1 2.pdf`)를 재검토하며 발견. PDF 17페이지의 "주문 승인/거절 예시 UI"는 재고 부족으로 PRODUCING으로 분기되는 순간, 화면에 "현재 재고", "부족분", "실생산량(206ea)", "총생산시간(165min)"을 함께 보여준다. 코드를 확인해보니 이 데이터 자체는 이미 전부 계산되어 있다 — `modules/console-mvc/controller/approval_controller.py`의 `approve()`는 PRODUCING 분기 시 `{"status": ..., "order": ..., "job": job}`을 반환하고 `job`(`ProductionJob`)에 `actual_quantity`/`total_time`이 들어 있다. 하지만 `modules/console-mvc/app/main.py`의 `_approve_order()`는 `result['status']`만 꺼내 `"승인 처리 완료: PRODUCING"`처럼 상태 문자열만 출력하고, 이미 계산되어 있는 `job` 정보는 버린다. 담당자가 이 정보를 보려면 별도로 "5.생산라인 조회" 메뉴로 다시 들어가야 한다.
- **영향**: 기능 자체(승인 자동 분기, 생산 계산 공식)는 정확히 PRD/PDF와 일치하고 버그는 아니다 — 순수하게 승인 시점의 즉각적인 피드백 정보 표시 여부에 대한 UX 갭이다. PDF가 이 화면을 "예시(자유롭게 결정)"라고 명시하긴 했지만, 부족분/실생산량 정보 자체를 승인 시점에 보여주는 것은 예시 UI 전반에서 일관되게 강조된 흐름이라 완전히 누락하는 것은 원 기획 의도와는 다소 거리가 있어 보인다.
- **선택지**:
  - (A) 그대로 둔다 — 생산라인 조회 메뉴에서 언제든 같은 정보를 확인할 수 있으므로 기능상 누락은 아니다.
  - (B) `console-mvc`의 `_approve_order()`/`render_...` 포맷터를 확장해, PRODUCING으로 분기된 경우 결과 메시지에 부족분·실생산량·총생산시간을 함께 출력한다 (오늘 진행한 정렬/안내문구 수정과 같은 성격의 View 레벨 개선, 서브모듈 코드 수정 필요, `docs/DECISIONS.md`에 남긴 기존 결정들과 충돌 없음).
- **결정**: B. 함께 출력하고 "재고 부족. 부족분 x ea 생산 승인하시겠습니까? (실생산량 y ea / z min)" 출력 후 다시 승인/거절 선택을 통해 최종 승인되도록 한다. 이는 기존의 "재고 확인 후 자동 분기"에 사용자 확인 단계를 하나 추가하는 것으로, 재고가 충분한 경우(즉시 CONFIRMED)에는 영향이 없다 — 이 확인 단계는 PRODUCING(재고 부족) 분기에만 적용된다.
- **구현 계획(scaffold)**: `ApprovalController`에 미리보기 전용 메서드 `preview_approval(order_id)`를 신설한다. 재고가 충분하면 `{"sufficient": True}`, 부족하면 상태를 변경하지 않고 `ProductionJob.from_shortage(...)`로 부족분/실생산량/총생산시간만 계산해 `{"sufficient": False, "shortage": ..., "actualQuantity": ..., "totalTime": ...}`를 반환한다(계산식은 기존 공식 재사용, 중복 구현 없음). `App._approve_order()`는 먼저 이 미리보기를 호출해, 충분하면 기존과 동일하게 즉시 승인하고, 부족하면 위 안내 문구를 출력한 뒤 Y/N을 다시 받아 Y면 `approve()`(PRODUCING, 큐 등록)를, N이면 `reject()`(REJECTED)를 호출한다. 승인 완료 메시지에도 `job.actual_quantity`/`job.total_time`을 함께 표시한다. 루트 통합 계층의 `_ApprovalControllerFacade`(`integration/app_wiring.py`)에도 `preview_approval` 패스스루를 추가해야 한다(스케줄러 동기화는 실제 상태 변경이 없는 미리보기 단계에서는 불필요).
- **반영한 문서**: 이 항목 자체(계획 포함).
- **반영한 코드**: `console-mvc`에 `ApprovalController.preview_approval()` 신설, `App._approve_order()`가 미리보기 → (부족 시) Y/N 재확인 → `approve()`/`reject()` 순으로 흐르도록 변경, 승인 완료 메시지에 실생산량/총생산시간 추가(`[ACTION] 2c864ce`). 루트 통합 계층 `_ApprovalControllerFacade`에 `preview_approval` 패스스루 추가(`[ACTION] 725a15e`). TDD로 구현, console-mvc 96개 + 루트 67개 테스트 모두 통과.

### [2026-07-15] data-monitor의 REJECTED 상태 포함 여부

- **배경**: 4개 서브모듈 최초 구현 후 `test-reviewer`가 발견. `modules/data-monitor`는 상태별 주문 집계에 `REJECTED`를 포함해서 구현됨.
- **문서 간 모순**:
  - `modules/data-monitor/docs/PRD.md` L15: "상태별 주문 건수(RESERVED/REJECTED/PRODUCING/CONFIRMED/RELEASE)" — REJECTED **포함** 명시
  - 같은 문서 L7: "메인 시스템(console-mvc) 내부의 '모니터링' 메뉴와는 별개"라고 스스로 독립 도구임을 선언
  - `modules/data-monitor/docs/HARNESS.md` L16: test-reviewer에게 "REJECTED 제외 여부는... 통합 저장소 PRD의 모니터링 정의를 따르는지 확인"하라고 지시 (루트 기준으로 검증하라는 뉘앙스)
  - 루트 `docs/PRD.md` §4 항목4: "상태별 주문 수 집계(REJECTED 제외)" — 단, 이는 `console-mvc`가 담당하는 메인 메뉴 6개 중 하나
  - 구현체의 코드 주석은 HARNESS.md를 근거로 REJECTED 포함을 정당화하고 있으나, HARNESS.md는 실제로는 반대 방향 검증을 지시하는 것이라 오해의 소지가 있는 인용임.
- **선택지**:
  - (A) `data-monitor`는 `console-mvc`의 "모니터링" 메뉴와 무관한 별도 관리자 도구이므로 REJECTED 포함이 맞다 → 현재 구현 유지, `HARNESS.md` L16의 체크 지시 문구만 수정(오해 소지 제거)
  - (B) 루트 시스템의 모니터링 의미를 그대로 따라야 한다 → `data-monitor`도 REJECTED 제외하도록 코드/PRD 수정
- **결정**: A. 데이터 관리는 지속적으로 추적하되(`data-persistence` 포함), console 창(`console-mvc`)에서는 REJECTED는 확인이 불가하도록 하기.
- **반영한 문서**: 루트 `docs/PRD.md`(§3 상태표, §4 항목4), 루트 `docs/SCHEMA.md`(§3 상태표), 루트 `docs/HARNESS.md`(docs-checker 점검 항목), `modules/data-monitor/docs/HARNESS.md`(L16 체크 지시 문구 수정), `modules/data-monitor/docs/PRD.md`(REJECTED 포함이 의도된 것임을 명시).
- **반영한 코드**: `modules/console-mvc`는 이미 `MonitorController`가 REJECTED를 제외하고 있어 코드 변경 불필요(확인만 함). `modules/data-monitor`의 `aggregator.py` 독스트링이 HARNESS.md를 잘못 인용하고 있어 인용 문구 수정.

### [2026-07-15] 생산 완료(PRODUCING → CONFIRMED) 전이의 담당 모듈 미정

- **배경**: `console-mvc`의 모델 레벨(`model/order.py`)에는 이 전이가 구현/테스트되어 있으나, 4개 모듈 어떤 PRD에도 이 전이를 트리거하는 메뉴/액션이 할당되어 있지 않음. `console-mvc`의 "생산라인 조회" 메뉴는 PRD상 명시적으로 읽기 전용.
- **선택지**: `console-mvc`의 "생산라인 조회" 메뉴를 확장해 완료 처리 액션을 추가하거나, 별도 자동화 로직(생산 큐 완료 시 자동 전이)으로 처리.
- **결정**: `PRODUCING → CONFIRMED` 전이는 메인 프로젝트(통합 계층)에서 진행 예정. 각 서브모듈은 passive한 동작 방식 유지 (전이를 스스로 트리거하지 않음).
- **반영한 문서**: 루트 `docs/PRD.md`(신규 §7 "메인 프로젝트 전용 책임" 항목1), 루트 `docs/HARNESS.md`(integration-builder 책임 목록), `modules/console-mvc/docs/PRD.md`(생산라인 조회 행에 책임 소재 명시).
- **반영한 코드**: 없음 — 통합 계층(`integration-builder`)이 실제로 착수할 때 구현. 서브모듈 코드는 현재 상태(모델 레벨 전이 지원, 트리거 없음)를 그대로 유지.

### [2026-07-15] data-persistence 기본 저장 경로가 CWD 상대경로

- **배경**: `SampleRepository.DEFAULT_PATH` / `OrderRepository.DEFAULT_PATH`가 `data/samples.json` / `data/orders.json`로, 프로세스의 현재 작업 디렉토리 기준 상대경로. 4개 모듈이 각각 다른 작업 디렉토리에서 실행되면 서로 다른 물리적 위치에 조용히 쓰고 읽게 되어 통합 시 데이터가 공유되지 않을 위험.
- **선택지**: `integration-builder` 단계에서 절대경로 또는 저장소 루트 기준 고정 경로로 wiring.
- **결정**: 제시된 선택지 그대로 채택.
- **반영한 문서**: 루트 `docs/PRD.md`(신규 §7 항목3), 루트 `docs/HARNESS.md`(integration-builder 책임 목록), `modules/data-persistence/docs/PRD.md`(경로 오버라이드 가능성과 책임 소재 명시).
- **반영한 코드**: 없음 — `integration-builder`가 실제 통합을 진행할 때 절대/고정 경로를 주입. `data-persistence`의 Repository는 이미 경로 오버라이드가 가능한 구조라 별도 코드 변경 불필요.

### [2026-07-15] Order.sampleId 참조 무결성 검증 주체 미지정

- **배경**: `docs/SCHEMA.md` L32는 "참조 무결성 필수"라고만 되어 있고 어느 모듈이 실제 검증(reject)을 수행하는지 명시하지 않음. `data-persistence`는 저장 계층 설계상 이 검증을 하지 않으며 PRD 범위 밖. `console-mvc`(주문 생성 UI)가 자연스러운 후보이나 문서상 명시적 할당 없음.
- **선택지**: `console-mvc`가 주문 생성 시 sampleId 존재 여부를 검증하도록 책임을 명시하고, `docs/SCHEMA.md`에 담당 모듈을 명기.
- **결정**: 무결성 검증 등 여러 모듈에 걸친 판단은 메인 프로젝트(통합 계층)에서 수행하는 것을 원칙으로 함. `console-mvc`, `data-persistence` 등 서브모듈은 passive하게 컨텐츠를 받아 동작을 수행하고 최소한의 error checking만 수행.
- **반영한 문서**: 루트 `docs/SCHEMA.md`(§2 sampleId 행), 루트 `docs/PRD.md`(신규 §7 항목2), 루트 `docs/HARNESS.md`(integration-builder 책임 목록), `modules/console-mvc/docs/PRD.md`·`modules/data-persistence/docs/PRD.md`(각각 참조 무결성이 자기 책임이 아님을 명시).
- **반영한 코드**: 없음 — 두 서브모듈 모두 이미 최소 형식 검증만 하고 있어 기존 구현이 결정과 일치. 실제 존재-여부 검증은 통합 계층 구현 시 추가.

### [2026-07-15] 4개 서브모듈을 하나의 실행 앱으로 묶는 방식

- **배경**: 각 서브모듈은 독립된 git 저장소이자 독립된 Python 패키지(`console-mvc`의 `model`/`controller`/`view`, `data_persistence`, `data_monitor`, `dummy_data_generator`)다. `integration-builder`가 실제로 착수하기 전에 이들을 어떻게 하나의 실행 앱으로 묶을지 정해야 한다. 참고로 루트에 구현 이전부터 존재하던(누가 만들었는지 불명확한) `pyproject.toml`(`name = "sampleordersystem-yongjinlee-22038808"`, `dependencies = []`)이 하나 있다.
- **선택지**:
  - (A) 각 서브모듈을 로컬 editable 패키지로 설치(`pip install -e modules/xxx`)해서 root에서 import
  - (B) 서브모듈 코드를 root repo 안으로 복사/vendor
  - (C) `PYTHONPATH`에 각 모듈의 `src`/루트를 추가해서 참조만
  - 부수 질문: 기존 루트 `pyproject.toml`을 (A) 방식의 시작점으로 채택할지, 출처를 먼저 확인할지
- **결정**: (C) 형식으로 구현하되, 각 모듈에 Interface class를 생성해서 메인 프로젝트는 해당 class만 import하여 사용하는 방식으로 구현. 두 모듈의 Interface 시그니처가 서로 다르면(예: `console-mvc`의 추상 Repository vs `data-persistence`의 구현체) 통합 계층에 어댑터를 둔다.
- **반영한 문서**: 루트 `docs/PRD.md`(§7 항목4 신설), 루트 `docs/HARNESS.md`(integration-builder 섹션에 모듈 결합 방식 명시).
- **반영한 코드**: `integration-builder` 구현 진행 중 — 루트 저장소에 통합 계층 패키지(경로 설정, Repository 어댑터, 주문 생성 서비스, 생산 완료 스케줄러)를 추가할 예정.

### [2026-07-15] 생산완료(PRODUCING → CONFIRMED) 트리거 방식

- **배경**: 담당 주체는 결정됨(메인 프로젝트/통합 계층, 위 "생산 완료 전이의 담당 모듈 미정" 항목 참조). 그러나 *어떻게* 트리거할지는 아직 정해지지 않았다.
- **선택지**:
  - (A) 콘솔에 "생산 완료 처리" 같은 새 메뉴/액션을 추가해 담당자가 수동으로 완료 처리
  - (B) 생산 큐의 예상 완료 시간이 지나면 자동으로 전이 (시간 시뮬레이션 필요)
  - (C) 그 외 방식
- **결정**: B. (구현 방식: 생산 큐 current job의 시작 시각을 통합 계층이 기록, 상호작용 시점마다 경과 시간이 `total_time`을 넘었는지 폴링해 자동 완료 처리. 완료 시 `sample.stock += actual_quantity`, `sample.stock -= order.quantity`, 주문을 `CONFIRMED`로 전이.)
- **반영한 문서**: 루트 `docs/PRD.md`(§7 항목1 구체화), 루트 `docs/HARNESS.md`(integration-builder 섹션).
- **반영한 코드**: `integration-builder` 구현 진행 중 — 통합 계층에 생산 완료 스케줄러 추가 예정.

### [2026-07-15] data-monitor에 재고 여유/부족/고갈 분류 추가 여부

- **배경**: `data-monitor` 구현 후 `test-reviewer`가 발견 — 모듈 PRD는 "현재 재고"만 요구하고 여유/부족/고갈 분류(루트 PRD §3)는 요구하지 않아 구현되지 않음(결함 아님, 범위 내). 관리자 도구 편의상 이 분류를 `data-monitor`에도 추가할지는 별도 결정 사항.
- **선택지**:
  - (A) 현재처럼 재고 수량만 표시 (범위 유지)
  - (B) `data-monitor`에도 여유/부족/고갈 분류를 추가 (PRD 확장 필요)
- **결정**: B. 여유/부족/고갈은 default로 1000/300/0으로 분류. 이 값은 console(command)를 통해 변경할 수 있도록 하기.
- **구현 해석(가정, 확인 필요)**: `console-mvc`의 수요 대비 상대 분류와 달리, 이 도구는 절대 재고 수량 기준 2단계 임계값으로 판정: `plenty_threshold`(기본 1000) 이상 → 여유, `shortage_threshold`(기본 300) 이상 `plenty_threshold` 미만 → 부족, `shortage_threshold` 미만(0 포함) → 고갈. 경계값 처리(이상/초과)가 의도와 다르면 알려주시면 수정하겠다.
- **반영한 문서**: `modules/data-monitor/docs/PRD.md`(기능 요구사항 항목2, 완료 기준에 추가).
- **반영한 코드**: `data-monitor` implementer 구현 진행 중.

### [2026-07-15] 참조무결성 검증 코드의 위치

- **배경**: sampleId 참조무결성 검증 주체는 결정됨(메인 프로젝트/통합 계층). 그러나 실제로 어느 코드 계층에 넣을지는 미정.
- **선택지**:
  - (A) 통합 계층에 별도 "주문 생성 서비스" 계층을 새로 만들어 그 안에서 검증
  - (B) `console-mvc`의 `order_controller`를 감싸는 통합용 wrapper를 만들어 그 안에서 검증
- **결정**: A
- **반영한 문서**: 루트 `docs/PRD.md`(§7 항목2 구체화), 루트 `docs/HARNESS.md`(integration-builder 섹션).
- **반영한 코드**: `integration-builder` 구현 진행 중 — 통합 계층에 주문 생성 서비스 추가 예정.

### [2026-07-15] data-persistence 저장 경로 고정 방식

- **배경**: `integration-builder`가 절대/저장소-루트 기준 고정 경로로 pin하기로 결정됨. 구체적 방식은 미정.
- **선택지**:
  - (A) 코드에 절대/저장소-루트 상대경로 하드코딩
  - (B) 환경변수나 설정 파일로 지정 가능하게 구성
- **결정**: 현 repo 안 경로로 하드코딩(A)
- **반영한 문서**: 루트 `docs/PRD.md`(§7 항목3 구체화), 루트 `docs/HARNESS.md`(integration-builder 섹션).
- **반영한 코드**: `integration-builder` 구현 진행 중 — 통합 계층에 저장소 루트 기준 고정 경로 설정 모듈 추가 예정.

### [2026-07-15] compliance-reviewer/scenario-tester 실행 시점

- **배경**: `docs/HARNESS.md`는 "모든 모듈이 갖춰지지 않아도 부분 통합 가능 — main이 순서를 지정"이라고만 되어 있고 구체적 기준은 없다.
- **선택지**:
  - (A) 4개 모듈이 모두 통합된 뒤 한 번에 compliance-reviewer/scenario-tester 실행
  - (B) `data-persistence`만 먼저 연결된 부분 통합 상태에서도 중간 점검(compliance-reviewer) 실행
- **결정**: A
- **반영한 문서**: 루트 `docs/HARNESS.md`(compliance-reviewer 섹션에 실행 시점 명시).
- **반영한 코드**: 없음 — 프로세스/순서에 대한 결정이며 코드 변경 대상 아님.
- **참고**: 이 결정은 "4개 서브모듈"이 모두 통합되는 시점(서브모듈 단위)에 대한 것이다. 아래 별도 결정(`docs/STEPS.md` Step 2 세분화)은 루트 저장소 자체의 통합 모듈 구현을 메뉴/기능 단위 서브스텝으로 나눴을 때, 그 서브스텝마다 리뷰를 반복할지에 대한 것으로 축이 다르다 — 서로 모순이 아니다.

### [2026-07-15] STEPS.md Step 2(통합 모듈 구현) 세분화 및 리뷰 반복 빈도

- **배경**: `docs/STEPS.md`의 통합 엔트리포인트 조립 단계가 "한 번에 다 조립"으로 뭉뚱그려져 있어 확인 단위가 너무 크다는 피드백. 세분화 필요.
- **선택지**:
  - (A) Step 2를 메뉴/기능 단위 서브스텝(2-1~2-7)으로 나누고, `compliance-reviewer`/`scenario-tester`를 각 서브스텝마다 반복 실행
  - (B) 사람 확인 체크리스트만 세분화하고, `compliance-reviewer`/`scenario-tester`는 Step 2의 모든 서브스텝이 끝난 뒤 한 번만 실행
- **결정**: A. Step 2를 시료관리/시료주문/승인거절/생산라인+자동전이/출고/모니터링/데이터영속성·외부도구연동 7개 서브스텝으로 나누고, 서브스텝마다 축소된 범위의 compliance-reviewer + scenario-tester를 반복 실행한다. Step 2 전체가 끝난 뒤에는 별도로 Step 3(전체 통합 E2E 시나리오)에서 한 번 더 종합 검증한다.
- **반영한 문서**: 루트 `docs/STEPS.md`(Step 2를 2-1~2-7로 분해, 각 서브스텝에 compliance-reviewer/scenario-tester 체크포인트 추가, 기존 Step 3/4를 새 Step 3 "전체 통합 E2E 시나리오"로 통합).
- **반영한 코드**: 없음 — 프로세스 결정.

### [2026-07-15] REJECTED 주문을 콘솔에서 직접 조회하는 방법

- **배경**: Step 2-3 확인 중 사용자가 REJECTED 처리한 주문을 콘솔 앱에서 확인할 방법이 없다는 것을 발견 (루트 PRD §4 항목4 "모니터링" 메뉴는 의도적으로 REJECTED를 집계에서 제외하도록 결정되어 있었고, 개별 주문 목록을 열람하는 메뉴 자체가 없었음).
- **선택지**:
  - (A) 이미 존재하는 `data-monitor` 독립 도구를 안내 (같은 `data/` 디렉토리를 읽기 전용으로 보면서 REJECTED 포함 전체 이력 제공)
  - (B) 통합 콘솔 앱(`console-mvc`) 자체에 "주문 이력 조회" 메뉴를 새로 추가 (REJECTED 포함 전체 주문 목록 + 상태별 필터)
- **결정**: 처음엔 (A)로 답변했으나, 사용자가 "console에서도 볼 수 있게" 재요청 → (B)로 변경. **[정정, 2026-07-15 재논의]** 최초 구현은 독립된 7번째 메뉴 "주문 이력 조회"로 추가했으나, 사용자가 "2. 시료 주문 메뉴 안에 전체 주문 조회 기능만 들어가면 좋겠다"고 재요청 → 독립 메뉴를 없애고 "시료 주문" 메뉴의 하위 옵션(`2.전체 주문 조회`)으로 이동. 상태별 필터 기능은 범위 축소로 함께 제거(전체 조회만 유지). 기존 "모니터링" 메뉴의 REJECTED 제외 규칙은 그대로 유지, 이 하위 옵션은 개별 주문 열람 용도로 REJECTED를 포함한다.
- **반영한 문서**: 루트 `docs/PRD.md`(§4 항목2에 통합, 독립 항목7 제거), `modules/console-mvc/docs/PRD.md`(메인 루프 요구사항 6개로 환원, 시료 주문 행에 반영, 완료기준 문구 수정).
- **반영한 코드**: `modules/console-mvc`에 `HistoryController` 추가(이제 `list_all()`만 제공) + `app/main.py`의 "시료 주문" 메뉴에 하위 옵션으로 연결(독립 메뉴/`_history_menu` 제거), 루트 `integration/app_wiring.py`는 코드 변경 없이 그대로 동작(같은 `app.history_controller` 속성을 참조), 루트 테스트에서 제거된 `list_by_status` 참조 정리. 콘솔 저장소는 `[PLAN] 90156f4`/`[ACTION] 1c33521`로 재커밋(원래 커밋은 push 전이라 리셋 후 재작성), 루트는 이 정정 커밋으로 반영.

### [2026-07-15] 생산 진행 중 시간 비례 부분 산출량 반영

- **배경**: Step 2-4 확인을 위해 사용자가 요청한 회귀 테스트("시료 - 수율 0.8, 재고 0 / 주문1(100개) 승인 → 부족분 100 → 실생산량 `ceil(100/0.8)=125`(사용자가 구두로 말한 157은 이 조건에서 나오는 값이 아니라 125로 정정) / 시간이 지나 30개 생산 / 주문2(10개) 승인 시 생산 없이 바로 CONFIRMED")를 작성하는 과정에서, 현재 `ProductionScheduler`는 job이 `total_time` 전액 경과해야만 한 번에 전량(`actual_quantity`) 완료 처리하고, 진행 중간에 비례해서 일부 수량만 재고에 반영하는 기능이 없다는 것이 확인됨. 이번엔 재고를 테스트에서 직접 주입해 시뮬레이션했으나, 사용자가 실제 기능으로 요청.
- **선택지**: (A) 현행 유지(전량 완료 방식) (B) 경과 시간에 비례해 부분 수량을 재고에 실시간 반영하는 기능을 통합 계층(`ProductionScheduler`)에 추가
- **결정**: B. `console-mvc`의 `ProductionJob`/`ProductionQueue`는 수정하지 않고(서브모듈 passive 원칙 유지), 통합 계층의 `ProductionScheduler`에 부분 진행률 계산·재고 반영 로직을 추가한다. 계산식: 경과분(`elapsed_minutes`) 기준 누적 완료 수량 = `floor(elapsed_minutes / total_time * actual_quantity)`(0~`actual_quantity` 범위로 클램프), 직전까지 반영한 누적 수량과의 차이(`delta`)만큼만 재고에 추가로 더한다. 최종 완료 시점에는 그동안 반영된 누적 수량을 제외한 나머지만 더하고, 기존과 동일하게 주문 수량만큼 차감한다(총 순증감은 기존과 동일하게 `actual_quantity - order.quantity`로 보존).
- **반영한 문서**: 이 항목 자체(별도 PRD 문구 추가는 생략 — `integration/production_scheduler.py` 자체 docstring/코드 주석으로 계산식과 근거를 명시).
- **반영한 코드**: `integration/production_scheduler.py`에 부분 진행률 반영 로직 추가 예정 (TDD로 구현 진행 중).

### [2026-07-15] 생산라인 조회 화면 상세화 (예상완료시각/주문량/재고/부족분)

- **배경**: 사용자가 Step 2-4 추가 요구로 생산 대기열 화면에 주문번호/주문량/재고/부족분/실생산량과 각 job의 예상완료시각을 함께 보여달라고 요청.
- **핵심 이슈**: 예상완료시각은 `ProductionScheduler`의 경과시간 커서(cursor)에 의존하는데, 이 커서는 통합 계층에만 존재한다(`console-mvc`의 `ProductionJob`/`ProductionQueue`는 의도적으로 시간 상태를 갖지 않음 — 기존 결정 "생산완료 트리거 방식" 참조). 주문량/재고도 `console-mvc`의 `ProductionController`가 원래 갖고 있지 않은 `order_repo`/`sample_repo` 접근이 필요.
- **결정**: 이 상세 화면 전체를 `console-mvc`를 수정하지 않고 통합 계층에 신규 모듈(`integration/production_dashboard.py`)로 구현한다. `ProductionScheduler`에 각 job(현재+대기)의 예상완료시각을 FIFO 누적으로 계산하는 메서드를 추가하고, 대시보드 모듈이 `ProductionQueue`(공개 API)·`OrderRepository`·`SampleRepository`·스케줄러를 조합해 행을 구성한다. `app_wiring.py`의 생산라인 메뉴는 기존 "폴링 후 위임" 방식 대신 이 상세 화면을 직접 출력하도록 완전히 대체한다. "부족분"은 승인 시점의 고정값이 아니라 **현재 재고 기준 실시간 값**(`max(주문량-현재재고, 0)`)으로 표시한다(과거값을 저장하려면 console-mvc 수정이 필요해 범위 밖으로 판단).
- **반영한 코드**: `integration/production_scheduler.py`(estimated_completion_times 추가), `integration/production_dashboard.py`(신규), `integration/app_wiring.py`(생산라인 메뉴 교체) — TDD로 구현 진행 중.

### [2026-07-15] 생산 큐/스케줄러 상태의 영속화 부재 (재시작 시 PRODUCING 주문이 영구 멈춤)

- **배경**: 사용자가 `python run.py`로 확인하던 중, PRODUCING 상태인 주문이 생산라인 조회에 보이지 않는 것을 발견. 원인은 `ProductionQueue`(job 목록)와 `ProductionScheduler`의 타이밍 상태(경과시간 커서, 부분진행 수량)가 메모리에만 존재하고 어디에도 영속화되지 않기 때문. `Order.status`는 `data-persistence`를 통해 정상적으로 파일에 저장되어 재시작 후에도 `PRODUCING`으로 남지만, 그 주문을 처리할 job은 재시작 시 사라져 해당 주문이 영구히 `CONFIRMED`로 전이되지 못하는 불일치가 발생.
- **선택지**:
  - (A) `Order`에 생산 정보(실생산량/총생산시간/생산시작시각 등) 필드를 추가해 저장 — `docs/SCHEMA.md`/`data-persistence`/`console-mvc` 3곳을 다시 열어야 하고, "타이밍 상태는 통합 계층 소유" 원칙과 어긋남.
  - (B) 통합 계층에 큐 상태를 별도로 영속화(`data/production_queue.json`) — `console-mvc`/`data-persistence` 무수정, 기존 원칙과 일관.
- **결정**: B.
- **쓰기 책임 주체**: 사용자 질의에 따라 추가 결정 — `ProductionScheduler`가 이미 재고/주문 갱신 시 저장소에 직접 쓰는 책임을 지고 있으므로(기존 `_complete_job`/`_credit_partial_progress`에서 `self._samples.update(...)`/`self._orders.update(...)` 직접 호출), 새 큐 저장소도 같은 원칙으로 `ProductionScheduler`가 직접 쓴다. 다만 job이 큐에 처음 들어가는 시점(`ApprovalController.approve()`, `console-mvc` 내부)은 스케줄러 밖에서 일어나므로, 기존 주문생성 파사드(`OrderCreationService`)와 같은 패턴으로 `approve()`를 감싸는 얇은 파사드를 통합 계층에 두고, 승인 직후 `scheduler.sync()`(신규 public 메서드, 실제 직렬화 로직은 스케줄러에만 존재)를 호출하도록 한다. 즉 쓰기 트리거는 두 지점(승인 파사드, `check_and_complete()` 내부)이지만 실제 직렬화/쓰기 로직은 스케줄러(및 그 repository) 한 곳에 모은다.
- **반영한 코드**: `integration/production_queue_repository.py`(신규, JSON 스냅샷 저장/복원), `integration/production_scheduler.py`(repository 주입, `sync()`/복원 메서드 추가), `integration/paths.py`(`PRODUCTION_QUEUE_PATH` 추가), `integration/app_wiring.py`(시작 시 스냅샷 로드해 큐 복원, 승인 컨트롤러 파사드로 감싸 승인 직후 동기화) — TDD로 구현 진행 중.

### [2026-07-15] 생산라인 조회 화면의 "총생산시간" → "남은시간"으로 교체

- **배경**: 사용자가 `python run.py`로 확인 중 "1분 지나도 시간이 안 바뀐다"고 문의. 원인 확인 결과 화면에 표시되던 값은 "총생산시간"(그 job 전체에 걸리는 고정된 총 소요시간)이었고, 이건 원래 시간이 지나도 바뀌지 않는 고정값이라 혼란을 유발함. "예상완료시각"(`estimatedCompletion`)도 `시작시각+총생산시간`으로 정의상 고정값이라 재조회해도 안 바뀌는 게 맞음(수학적으로 경과시간 항이 상쇄됨) — 이건 버그가 아니라 실시간성이 체감되는 값이 화면에 없었던 것.
- **결정**: "총생산시간" 컬럼을 삭제하고, 매 조회마다 실제로 값이 줄어드는 **"남은시간"**(`remainingMinutes`, `estimatedCompletion - 지금시각`)을 추가한다. "예상완료시각"은 그대로 유지(고정 목표 시각으로서 의미가 있으므로).
- **구현 메모**: `ProductionScheduler`에 현재 시각을 노출하는 `now()`를 추가하고, `production_dashboard.build_rows()`에서 `estimated_completion_times()` 결과와 `now()`를 이용해 `remainingMinutes`를 계산한다(기존 FIFO 누적 로직을 중복 구현하지 않음).
- **이번엔 스캐폴드 생략**: 사용자 지시에 따라 별도 `[PLAN]` 스캐폴드 커밋 없이, 이 결정 기록만 `[PLAN]`으로 커밋하고 바로 `[ACTION]` 구현으로 진행한다.
- **반영한 코드**: `integration/production_scheduler.py`(`now()` 추가), `integration/production_dashboard.py`(`totalTime` 제거, `remainingMinutes` 추가 및 렌더링 반영) — 구현 진행 중.
