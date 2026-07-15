# 통합 프로젝트 구현 단계 (STEPS)

이 문서는 통합 계층(루트 저장소, `integration-builder`)의 구현을 작은 단계로 쪼갠 것이다. `docs/HARNESS.md`의 `integration-builder` 역할과 `docs/PRD.md` §7 "메인 프로젝트 전용 책임", `docs/DECISIONS.md`의 결정 사항을 실제 코드로 옮기는 순서를 정의한다. 서브모듈(`modules/*`)에는 이 문서를 두지 않는다 — 통합 프로젝트 전용.

## 커밋 컨벤션 (이 문서 기준 작업 시)

각 스텝은 아래 순서로 진행한다:

1. **스텝 착수 시**: 그 스텝에서 결정이 필요한 사항이 있으면 `docs/DECISIONS.md`에 등록하고, 설계/계획 내용(무엇을 어떻게 만들지)을 문서에 추가한 뒤 `[PLAN]` 커밋.
2. **구현**: 실제 코드를 TDD로 작성.
3. **사람 확인**: 아래 각 스텝의 "확인 체크리스트"를 사람 파트너가 직접 확인.
4. **확인 완료 후**: `[ACTION]` 커밋으로 마무리. (확인 전에는 구현이 되어 있어도 `[ACTION]`으로 확정 커밋하지 않는다 — 즉 작업 중 코드는 스텝 완료 전까지 커밋하지 않거나, 필요하면 WIP로만 남겨두고 사람 확인 후 정식 `[ACTION]` 커밋을 만든다.)

## 진행 상태 범례

`⬜ 대기` / `🔄 진행 중` / `✅ 완료(사람 확인 완료)`

---

## Step 1 — 통합 계층 기반 구축 (모듈 결합 + 저장 경로 고정 + Repository 어댑터 + 주문생성 서비스 + 생산완료 스케줄러)

사람이 한 번에 확인하는 단위가 하나의 스텝이므로, 아래 4가지를 하나의 스텝으로 묶는다 (이전 버전의 Step 0~3 통합).

**구현 목표**
- `sys.path` 부트스트랩: `modules/console-mvc`, `modules/data-persistence`를 코드 수정 없이 import 가능하게 연결 (PYTHONPATH 방식, 결정 완료).
- 저장 경로 고정 모듈: `data/samples.json`, `data/orders.json`을 이 저장소(루트) 위치 기준 절대경로로 계산 (CWD 무관, 하드코딩, 결정 완료).
- `console-mvc`의 추상 `SampleRepository`/`OrderRepository` 인터페이스를 `data-persistence`의 실제 JSON 기반 구현체로 감싸는 어댑터.
- 통합 계층에 별도의 "주문 생성 서비스" 계층을 만들어, `sampleId` 존재 여부를 먼저 검증한 뒤 `console-mvc`의 `OrderController.place_order`에 위임 (결정 완료: Controller wrapper가 아니라 별도 서비스).
- 생산 큐의 현재(front) 작업 시작 시각을 기록하고, 경과 시간이 `total_time`(분)을 넘으면 자동으로 `PRODUCING → CONFIRMED` 전이하는 스케줄러 (결정 완료: 자동, 상호작용 시점 폴링 방식). 완료 시 재고 반영: `stock += actual_quantity`, `stock -= order.quantity`.

**확인 체크리스트** (사람 파트너 위임에 따라 main이 직접 수행 및 검증, 2026-07-15)
- [x] 저장소를 어느 디렉토리에서 실행해도(`cd` 위치와 무관하게) 항상 같은 절대 경로를 가리키는지 — 다른 CWD(`/tmp`)에서 직접 import해 확인
- [x] `modules/console-mvc`, `modules/data-persistence`의 기존 코드를 전혀 수정하지 않았는지 — `git status` 확인, 변경 없음
- [x] 데이터 파일이 저장될 실제 디렉토리 위치가 기대한 곳이 맞는지 — 루트 저장소 안 `data/` 디렉토리로 확인
- [x] 시료 등록(어댑터 경유) 후 재시작해도 데이터가 남아있는지 — 새 Repository 인스턴스로 재조회해 확인
- [x] 이미 존재하는 id로 등록 시 에러가 나는지 — 확인
- [x] 존재하지 않는 id를 update 시 에러가 나는지 — 확인
- [x] 재고(`yield`, `stock` 등) 값이 두 모듈 사이에서 깨지지 않고 그대로 전달되는지 — 확인
- [x] 주문 상태(enum vs 문자열) 변환이 양방향으로 정확한지 — 확인
- [x] 존재하지 않는 시료 ID로 주문 생성을 시도하면 거부되는지 — `UnknownSampleError`로 명확히 거부됨 확인
- [x] 정상 시료 ID로 주문 생성 시 `RESERVED` 상태 주문이 실제로 생성·저장되는지 — 확인
- [x] 주문번호 형식(`ORD-YYYYMMDD-NNNN`)이 올바르게 생성되는지 — 확인
- [x] 생산 시간이 지나기 전에는 전이가 일어나지 않는지 — 확인
- [x] 생산 시간이 지나면 자동으로 `CONFIRMED`로 바뀌는지 — 확인
- [x] 완료 후 재고 수량이 기대한 값(초과 생산분 반영)으로 정확히 바뀌는지 — 확인
- [x] 생산 큐에 여러 건이 밀려 있을 때 FIFO 순서대로, 밀린 건들이 한 번에 몰아서 처리되는지 — **버그 발견 및 수정**: 기존 구현은 오래 방치 후 폴링 시 첫 job만 완료되고 다음 job은 "지금"부터 새로 시간을 재기 시작했음. per-order_id 시작시각 dict를 단일 롤링 cursor로 교체해, 완료 시 소비한 시간만큼만 cursor를 전진시켜 남은 여유시간이 다음 job으로 이월되도록 수정. 회귀 테스트 추가, 재확인 완료 (`[ACTION]` 커밋 `8cfecb2`).
- [x] 스케줄러가 실제로 언제 호출되는지(메뉴 진입 시 등) — `_production_menu`/`_monitor_menu` 진입 시 + 앱 시작 시 폴링. 코드로 확인, 납득 가능한 설계로 판단.
- [x] `app_wiring.py`의 monkey-patch 방식 — `console-mvc`의 `App`이 Repository 주입/훅 확장점을 제공하지 않는 제약 하에서 서브모듈 코드를 건드리지 않는 합리적인 절충안으로 판단. 코드에 근거와 함께 상세히 문서화되어 있음.

상태: ✅ 완료 — `[ACTION]` 커밋 `9df47ad`, `328f393`, `8cfecb2` (마지막 커밋이 검증 중 발견된 버그 수정)

---

## Step 2 — 통합 모듈 구현 (메뉴/기능 단위로 세분화)

Step 1(공통 기반: 어댑터/서비스/스케줄러)을 바탕으로, `console-mvc`의 `App`을 실제로 조립하는 작업을 메뉴/기능 단위 서브스텝으로 나눈다. **각 서브스텝마다 사람 확인 체크리스트뿐 아니라 `compliance-reviewer`와 `scenario-tester`도 그 서브스텝 범위로 축소해서 반복 실행한다** (결정 완료 — 전체 통합이 다 끝난 뒤 한 번만 돌리지 않는다. 근거: `docs/DECISIONS.md`). 서브스텝 순서는 메뉴 간 의존 관계를 따른다 (주문은 시료가 있어야 하고, 생산완료는 승인/거절 이후에만 발생하는 식).

### Step 2-1 — 시료 관리 메뉴 통합

**구현 목표**: 등록/조회/이름검색이 실제 `data-persistence` 저장소를 통해 동작하도록 조립.

**확인 체크리스트**
- [x] 시료 등록 → 조회 시 방금 등록한 시료가 보이는지 — scenario-tester가 실제 통합 코드 경로로 확인
- [x] 이름 검색이 부분 일치로 동작하는지 — 확인 (일치/불일치 양쪽 케이스)
- [x] 등록한 시료가 JSON 파일에 실제로 기록되는지 — 확인

**compliance-reviewer 체크포인트**: ✅ PASS — JSON 저장 경로 정상, `Sample.__post_init__` 검증이 쓰기/읽기 양쪽에서 실행됨, View/Controller 역할 분리 유지, PRD 등록/조회/검색 3개 기능 모두 도달 가능. 경미한 이슈 1건 발견(`docs/DECISIONS.md` "console-mvc의 Sample id 형식(S-NNN) 미검증" 등록, 통합 계층이 만든 문제 아님, 결정 대기).

**scenario-tester 체크포인트**: ✅ PASS — 실제 `build_app()` 경유로 등록→전체조회→이름검색(일치)→이름검색(불일치, 빈 결과 확인)→JSON 파일 직접 확인까지 전부 실행, 흔적 없이 정리됨.

상태: ✅ 완료

### Step 2-2 — 시료 주문 메뉴 통합 (참조무결성 서비스 경유)

**구현 목표**: 주문 생성이 Step 1의 `OrderCreationService`(sampleId 검증)를 거쳐 처리되도록 조립.

**확인 체크리스트**
- [x] 존재하는 시료로 주문 시 `RESERVED` 주문 생성 — scenario-tester가 실제 통합 코드 경로로 확인
- [x] 존재하지 않는 시료로 주문 시 거부되고 명확한 에러 메시지 표시 — `UnknownSampleError`(ValueError 서브클래스)로 거부, 영속화 이전에 차단됨 확인
- [x] 주문번호 형식이 올바른지 — `ORD-YYYYMMDD-NNNN` 형식 확인

**compliance-reviewer 체크포인트**: ✅ PASS — "시료 주문" 메뉴가 `_OrderControllerFacade`를 통해 실제로 `OrderCreationService`를 경유(우회 경로 없음), 서비스 자체 sampleId 검증 + `OrderController`의 기존 검증이 독립적으로 둘 다 존재(결정한 defense-in-depth 그대로), Step 2-1과 동일한 JSON 영속화 경로 사용, `UnknownSampleError`가 앱의 기존 `try/except ValueError`에 안전하게 잡혀 크래시 없음.

**scenario-tester 체크포인트**: ✅ PASS — 실제 `build_app()` 경유로 등록→주문(RESERVED, 주문번호 형식 확인, orders.json 기록 확인)과 존재하지 않는 시료ID 주문 시도(거부, orders.json 미기록 확인) 두 시나리오 모두 통과, 흔적 없이 정리됨.

상태: ✅ 완료 (사람 확인 완료)

### Step 2-3 — 주문 승인/거절 메뉴 통합

**구현 목표**: `RESERVED` 목록 조회, 승인 시 재고 확인 후 `CONFIRMED`/`PRODUCING` 자동 분기, 거절 시 `REJECTED` 처리가 실제 데이터로 동작하도록 조립.

**확인 체크리스트**
- [x] 재고 충분한 주문 승인 시 `CONFIRMED` + 재고 차감 — scenario-tester가 실제 통합 코드 경로로 확인 (100→90)
- [x] 재고 부족한 주문 승인 시 `PRODUCING` + 생산 큐 등록 — 공식값 검증 완료 (실생산량 20, 총생산시간 100 = `ceil(10/0.5)`, `5×20`)
- [x] 거절 시 `REJECTED`로 전이 — `orders.json` 반영 확인

**compliance-reviewer 체크포인트**: ✅ PASS — 승인/거절 컨트롤러가 실제 JSON 어댑터에 정상 연결됨, 생산 계산 공식이 루트 PRD와 정확히 일치하며 통합 계층에서 변형 없음, `ApprovalController`와 `ProductionScheduler`가 `App.__init__`에서 단 한 번 생성된 동일한 `ProductionQueue` 인스턴스를 공유함을 확인(Step 1 자동완료 스케줄러와의 교차 검증), 재고 부족 분기에서 이중 차감 위험 없음.

**scenario-tester 체크포인트**: ✅ PASS — 13개 체크 전부 통과(재고충분→CONFIRMED, 재고부족→PRODUCING+큐등록+공식값 일치, 거절→REJECTED 영속화, Step 1 스케줄러가 실제로 job을 완료 처리하는 교차검증까지).

**추가 반영 사항 (이 스텝 확인 중 발견 및 추가, 이후 정정됨)**: 사람 파트너가 확인 중 REJECTED 처리한 주문을 콘솔에서 볼 방법이 없다는 것을 발견. 결정 근거: [DECISIONS.md](DECISIONS.md) "REJECTED 주문을 콘솔에서 직접 조회하는 방법". 최초에는 `console-mvc`에 독립된 7번째 메뉴 "주문 이력 조회"(`HistoryController`, 전체 조회 + 상태별 필터)로 구현했으나, 사람 파트너 재요청으로 **"시료 주문" 메뉴의 하위 옵션(`2.전체 주문 조회`)으로 이동, 상태별 필터는 범위 축소로 제거**(`console-mvc` `[PLAN] 90156f4`/`[ACTION] 1c33521`). 통합 계층(`app_wiring.py`)은 코드 변경 없이 동일하게 동작(같은 `app.history_controller` 속성 참조), 루트 테스트만 제거된 메서드 참조 정리. TDD로 구현, `console-mvc` 89개 테스트 + 루트 통합 40개 테스트 모두 통과. 기존 "모니터링" 메뉴의 REJECTED 제외 규칙은 그대로 유지됨을 함께 확인. 사람 파트너가 `python run.py`로 실제 동작 확인 완료.

상태: ✅ 완료 (사람 확인 완료 — 원 스코프 3항목 + 추가 기능 "주문 이력 조회" 모두 포함)

### Step 2-4 — 생산라인 조회 + 생산완료 자동전이 통합

**구현 목표**: 생산 큐 상태 조회 메뉴와 Step 1의 자동전이 스케줄러가 실제 앱 흐름 안에서 맞물려 동작하도록 조립.

**확인 체크리스트**
- [x] 생산 중 작업/대기 큐가 실제로 조회되는지 — scenario-tester가 실제 `_production_menu()` 경유로 확인
- [x] 생산 시간 경과 시 자동으로 `CONFIRMED` 전이되고 재고가 반영되는지 — 공식값 정확히 일치(실생산량 20, 총생산시간 100), 재고 반영 확인

**compliance-reviewer 체크포인트**: ✅ PASS — 메뉴 진입 시 폴링이 화면 표시보다 먼저 실행됨, FIFO 순서가 통합 계층에서 재정렬 없이 유지됨, 시작 폴링+메뉴 폴링 중복 호출에도 스케줄러가 안전한 no-op 구조라 이중 반영 위험 없음, PRD §4 항목5 문구와 정확히 일치.

**scenario-tester 체크포인트**: ✅ PASS — 17개 체크 통과. 단일 job 전체 생명주기 확인 + 2개 job이 밀린 상태에서 메뉴 1회 진입만으로 둘 다 완료되는 백로그 교차검증(Step 1 버그수정)까지 실제 메뉴 경로로 확인.

**추가 반영 사항 (이 스텝 확인 중 사람 파트너가 요청해 추가)**: 회귀 테스트 작성 중 "생산 진행 중 일부 수량이 시간에 비례해 재고에 반영되는" 실제 기능이 없다는 것이 확인되어, 사람 파트너가 이를 신규 기능으로 요청. 결정 근거: [DECISIONS.md](DECISIONS.md) "생산 진행 중 시간 비례 부분 산출량 반영". `console-mvc`는 수정하지 않고 통합 계층(`ProductionScheduler`)에 `floor(elapsed/total_time*actual_quantity)` 기반 부분 진행률 반영 로직을 추가(완료 시점엔 이미 반영된 수량을 제외한 나머지만 더해 이중 반영 방지). TDD로 구현, 40개 테스트 통과(`[ACTION]` 커밋 `11fcbb7`). 사용자가 원래 요청한 시나리오(시료 수율 0.8/재고0, 주문1 100개 승인 → 실생산량 125(구두로 말한 157은 이 조건과 맞지 않아 정정) → 30분 경과 시 30개 실제 반영 → 주문2 10개는 생산 없이 바로 CONFIRMED → 이후 주문1 완료)를 실제 기능으로 검증하는 회귀 테스트로 갱신(`[ACTION]` 커밋 `8050fc9`).

**추가 반영 사항 2 (생산라인 조회 화면 상세화)**: 사람 파트너가 생산 대기열 화면에 주문번호/주문량/재고/부족분/실생산량과 각 job의 예상완료시각을 함께 보여달라고 요청. 결정 근거: [DECISIONS.md](DECISIONS.md) "생산라인 조회 화면 상세화". `ProductionScheduler.estimated_completion_times()`로 FIFO 누적 예상완료시각을 계산하고, 신규 `integration/production_dashboard.py`가 큐+Order+Sample+스케줄러를 조합해 상세 행을 구성. `app_wiring.py`의 생산라인 메뉴를 상세 화면으로 완전 교체(console-mvc 무수정). "부족분"은 승인 시점 고정값이 아니라 현재 재고 기준 실시간 값으로 표시. TDD로 구현(스캐폴드 `[PLAN] 7938f80` → 구현 `[ACTION] d942eca`).

**추가 반영 사항 3 (생산 큐/스케줄러 상태 영속화)**: `python run.py`로 확인 중 PRODUCING 주문이 재시작 후 생산라인 조회에 안 보이는 것을 발견 — 큐/타이밍 상태가 메모리에만 있어 재시작 시 사라지던 버그. 결정 근거: [DECISIONS.md](DECISIONS.md) "생산 큐/스케줄러 상태의 영속화 부재". 신규 `integration/production_queue_repository.py`(`data/production_queue.json`)로 큐+커서+부분진행수량 스냅샷 저장/복원, `ProductionScheduler.sync()`/`restore_state()` 추가, 승인 직후 동기화하는 `_ApprovalControllerFacade` 추가. `console-mvc`/`data-persistence` 무수정. 스캐폴드(`[PLAN] 8077cc2`) → 구현(`[ACTION] 31aeb36`).

**추가 반영 사항 4 (총생산시간 → 남은시간)**: "1분 지나도 화면이 안 바뀐다"는 문의 — "총생산시간"은 원래 불변값이라 정상이었지만 실시간성이 안 느껴지는 UX 문제였음. "총생산시간" 삭제, 매 조회마다 실제로 줄어드는 "남은시간" 추가(예상완료시각은 고정 목표로 유지). 스캐폴드 생략, `[PLAN] 75097c0` → `[ACTION] 72b8d68`.

**추가 반영 사항 5 (버그 수정: 실제 앱에서 패치 미반영)**: 사람 파트너가 `python run.py`로 실제 확인하다가 "여전히 총생산시간이 보인다"고 재현 — `App.__init__`이 `_main_actions` 딕셔너리에 `self._production_menu`/`self._monitor_menu`의 바인드된 메서드 참조를 그대로 저장해두는데, 통합 계층은 인스턴스 속성만 재할당해서 실제 메뉴 진입 경로(`App.run()` → `_main_actions`)는 계속 옛날 메서드를 쓰고 있었음. 기존 테스트는 `app._production_menu()`를 직접 호출해 검증해서 이 버그를 놓쳤음(`app.run()`을 구동하는 회귀 테스트 추가로 재발 방지). `[ACTION] e648c38`.

**개발 편의 도구**: `scripts/seed_dummy_data.py` 신규 추가 — `python scripts/seed_dummy_data.py step2-4` 실행 시 `dummy-data-generator` 배경 데이터 + 실제 승인 흐름으로 만든 PRODUCING job(현재 1 + 대기 1)을 세팅. 프로덕션 코드 아님(`[ACTION] 38705d3`).

상태: ✅ 완료 (사람 확인 완료 — 원 스코프 2항목 + 추가기능 5건 모두 포함, 66개 테스트 통과)

### Step 2-5 — 출고 처리 메뉴 통합

**구현 목표**: `CONFIRMED` 목록 조회 → 선택 출고 → `RELEASE` 전이가 실제 데이터로 동작하도록 조립.

**확인 체크리스트**
- [x] `CONFIRMED` 주문만 출고 대상으로 보이는지 — scenario-tester가 실제 `app.run()` 경유로 확인 (RESERVED는 목록에 안 보임, 출고 후 목록에서 사라짐)
- [x] 출고 처리 후 `RELEASE`로 전이되고 재조회 시 반영되는지 — `orders.json` 직접 확인

**compliance-reviewer 체크포인트**: ✅ PASS — `release_controller`가 실제 JSON 어댑터에 정상 연결됨. Step 2-4의 `_main_actions` 버그 패턴이 여기 해당하는지 직접 추적해서 확인 — `_release_menu`는 `self.release_controller`를 호출 시점마다 즉석에서 조회(속성 접근은 항상 최신값)하는 구조라 애초에 패치가 필요 없는, 다른 버그 클래스임을 근거와 함께 확인. `CONFIRMED → RELEASE` 전이가 Controller/Model 양쪽에서 이중 방어됨.

**scenario-tester 체크포인트**: ✅ PASS — 반드시 `app.run()`(실제 메뉴 디스패치 경로)으로만 구동해 검증. 재고충분 승인→CONFIRMED→출고→RELEASE(`orders.json` 반영 확인), RESERVED 주문 출고 시도 거부, 이미 RELEASE된 주문 재출고 시도 거부, CONFIRMED 목록에 CONFIRMED만 표시 모두 확인.

**개발 편의**: `scripts/seed_dummy_data.py step2-5` 추가 — CONFIRMED 1건(출고 가능) + RESERVED 1건(목록에 안 보여야 함)을 실제 승인 흐름으로 생성 (`[ACTION] a33db56`).

상태: ✅ 완료 (사람 확인 완료)

### Step 2-6 — 모니터링 메뉴 통합

**구현 목표**: 상태별 집계(`REJECTED` 제외)와 재고 현황(여유/부족/고갈)이 실제 데이터로 동작하도록 조립.

**확인 체크리스트**
- [x] 상태별 집계에서 `REJECTED`가 제외되는지 (결정 완료 사항) — scenario-tester가 실제 `app.run()` 경유로 확인 (RESERVED/PRODUCING/CONFIRMED 1/1/1, REJECTED 미표시)
- [x] 재고 여유/부족/고갈 분류가 수요 대비 상대값으로 정확히 계산되는지 — 재고0/수요10 시료 → 고갈, 재고90/수요13 시료 → 여유 확인

**compliance-reviewer 체크포인트**: ✅ PASS — `app.monitor_controller`가 실제 JSON 어댑터에 정상 연결됨, `_main_actions["4"]`가 `_monitor_menu`와 함께 갱신되어 있어 Step 2-4 버그 재발 없음, `status_counts()`가 REJECTED를 구조적으로 제외, `stock_status()`가 `data-monitor`의 절대 임계값 방식과 구분되는 수요-상대 분류를 사용함을 확인.

**scenario-tester 체크포인트**: ✅ PASS — `app.run()`(실제 메뉴 디스패치 경로, "4"→"1"→"2"→"0"→"0")으로 구동해 RESERVED/PRODUCING/CONFIRMED 상태별 집계(1/1/1)와 REJECTED 미노출, 재고 여유/고갈 분류 모두 확인.

**추가 반영 사항 (이 스텝 확인 중 사람 파트너가 발견)**: 모니터링/시료/주문 조회 화면에서 한글과 영문이 섞인 컬럼(이름, 고객명)의 정렬이 행마다 어긋나는 것을 발견 — 원인은 `modules/console-mvc/view/formatters.py`가 f-string 패딩(`:<N`)을 문자 개수 기준으로 계산하는데, 한글은 터미널에서 실제로 2칸 폭을 차지해 한글 비중이 다른 행끼리 뒤따르는 컬럼이 어긋났던 것. `unicodedata.east_asian_width` 기반의 표시폭 계산 헬퍼(`_display_width`/`_pad`)를 추가해 `render_samples`/`render_orders`/`render_stock_status`에 적용(순수 View 포맷팅 수정이라 별도 DECISIONS.md 항목 없이 진행). 회귀 테스트 추가, console-mvc 90개 테스트 + 루트 66개 테스트 모두 통과. `console-mvc` `[ACTION] 36ff9c1`.

**추가 반영 사항 2 (여유/부족/고갈 분류 기준 안내 추가)**: 재고 현황 화면이 여유/부족/고갈만 표시하고 분류 기준을 알려주지 않아 헷갈린다는 피드백. `render_stock_status` 출력 맨 위에 실제 분류 로직(`MonitorController._classify`)과 일치하는 기준 한 줄(여유=재고>=수요 / 부족=0<재고<수요 / 고갈=재고=0)을 추가. `console-mvc` `[ACTION] 9655bb8`.

**개발 편의 도구**: `scripts/seed_dummy_data.py step2-6` 추가 — RESERVED/PRODUCING/CONFIRMED/REJECTED 각 1건(S-960, S-961 두 시료에 분산, 여유/고갈 상태 모두 재현) 실제 승인/거절 흐름으로 세팅.

상태: ✅ 완료 (사람 확인 완료)

### Step 2-7 — 데이터 영속성 + 외부 도구 연동 확인

**구현 목표**: 앱을 재시작해도 데이터가 유지되고, `dummy-data-generator`/`data-monitor`가 같은 데이터 디렉토리를 공유해 정상 연동되는지 확인.

**구현 계획 (이 스텝은 순수 검증 스텝 — 신규 통합 코드 없음)**
Step 1에서 이미 저장 경로를 저장소 루트 기준 절대경로(`integration/paths.py`)로 고정했고, `data-monitor`(`python -m data_monitor <data_dir>`)와 `dummy-data-generator`(`run.py --data-dir <dir>`)는 둘 다 데이터 디렉토리를 인자로 받는 구조라 이미 같은 디렉토리를 가리킬 수 있다. 따라서 이 스텝에서 새로 작성할 통합 코드는 없고, `scenario-tester`가 세 프로세스(메인 앱 `build_app()`, `dummy-data-generator`, `data-monitor`)를 같은 임시 데이터 디렉토리로 실제 구동해 교차 검증하는 것이 계획의 전부다:
1. `build_app()`으로 시료/주문 등록 → 새 `build_app()` 인스턴스(재시작 시뮬레이션)로 재조회해 유지되는지 확인.
2. `dummy-data-generator`의 `run.py --data-dir <같은 디렉토리>`로 데이터 추가 → 메인 앱에서 재조회해 보이는지 확인.
3. `data_monitor.repository.ReadOnlyJsonRepository(<같은 디렉토리>)`로 동일 데이터가 보이는지, `REJECTED` 포함 집계 등 이 도구만의 규칙이 깨지지 않는지 확인.
불일치가 발견되면 그 시점에 원인(스키마 필드명 차이 등)을 `docs/DECISIONS.md`에 기록하고 대응한다.

**확인 체크리스트**
- [x] 앱을 껐다 켜도 이전 데이터가 유지되는지 — scenario-tester가 두 번째 독립 `build_app()` 인스턴스로 확인
- [x] `dummy-data-generator`로 생성한 데이터가 이 앱에서 정상 조회되는지 — 시료 수 1→7로 반영 확인
- [x] `data-monitor`를 같은 데이터 디렉토리로 띄웠을 때 동일한 데이터가 보이는지 — 시료/주문 ID 목록 완전 일치 확인

**compliance-reviewer 체크포인트**: 4개 서브모듈이 공유 스키마(`docs/SCHEMA.md`)를 실제로 동일하게 해석하고 있는지(교차 도구 데이터 왕복 시 깨지는 필드가 없는지).

**scenario-tester 체크포인트**: "dummy-data-generator로 데이터 생성 → 메인 앱에서 조회 → data-monitor에서도 동일 데이터 확인" 시나리오.

상태: ✅ 완료 (사람 확인 완료)

---

### Step 2-8 — 원본 PDF 재검토를 통한 누락 구현사항 점검

**구현 목표**: Step 3(전체 통합 E2E) 진입 전, 원본 과제 PDF(`[CRA_AI] Day3_개인과제_반도체시료관리_r1 2.pdf`)를 처음부터 다시 읽고 지금까지의 구현·문서와 대조해 빠진 요구사항이 있는지 점검한다. 신규 코드 작업이 아니라 문서 재검토 스텝이라 `docs/DECISIONS.md`에 발견 사항을 기록하는 것으로 마무리한다.

**점검 결과**: 6개 메인 메뉴(시료 관리/시료 주문/승인·거절/모니터링/생산라인 조회/출고 처리), 주문 상태 전이 규칙, 생산 계산 공식(`ceil(부족분/수율)`, `평균생산시간*실생산량`), FIFO 스케줄링, 재고 여유/부족/고갈 분류, 메인 메뉴 요약 정보 등 PDF의 기능 명세(Chapter 2)는 모두 구현·검증됐음을 확인. 발견된 갭 1건을 `docs/DECISIONS.md`에 등록:

- **주문 승인 결과 화면에 실생산량/총생산시간 미표시**: PDF의 승인 예시 화면은 재고 부족 분기 시 부족분·실생산량·총생산시간을 함께 보여주는데, `console-mvc`의 `ApprovalController.approve()`는 이 값을 이미 계산해 반환하지만(`job.actual_quantity`/`job.total_time`) `app/main.py`의 `_approve_order()`가 상태 문자열만 출력하고 버리고 있음. 기능 결함은 아니고(생산라인 조회 메뉴에서 확인 가능) 승인 시점 즉시 피드백이 빠진 UX 갭. 대응 여부는 사람 파트너 결정 대기.

상태: ✅ 완료 (PDF 재검토 완료, 발견 사항은 `docs/DECISIONS.md` 대기 중 항목으로 등록, 코드 변경 없음)

---

## Step 3 — 전체 통합 E2E 시나리오 (최종 확인)

Step 2의 모든 서브스텝이 개별적으로 통과한 뒤, 메뉴들을 조합한 전체 플로우를 한 번에 검증하는 마지막 단계.

**구현 목표**: 개별 기능이 아니라 "시료 등록 → 주문 → 승인(재고부족 유도) → 생산완료 대기 → 출고 → 모니터링 확인"으로 이어지는 하나의 연속된 시나리오가 끝까지 깨지지 않는지 확인.

**구현 계획**: 신규 코드 없이(전 서브스텝에서 이미 구현 완료) 검증만 진행한다. `compliance-reviewer`/`scenario-tester`를 실제 `build_app()` + `app.run()` 경로로 구동해 아래 연속 시나리오를 하나의 세션에서 끝까지 실행:
1. 시료 등록(수율 낮게 설정해 재고부족 유도가 쉽도록) → 시료 조회로 확인
2. 주문 접수(재고 0이라 부족분 발생하도록 수량 설정) → 시료 주문 메뉴의 전체 주문 조회로 RESERVED 확인
3. 주문 승인 → Step 2-8에서 추가한 부족분/실생산량 안내 및 Y 재확인 → PRODUCING 확인
4. 생산라인 조회 진입(시간 미경과 시 대기 확인) → 시간 경과 후 재진입 → 자동 완료(CONFIRMED) 확인, 재고 반영 확인
5. 출고 처리(CONFIRMED 목록 → 출고 → RELEASE)
6. 모니터링(상태별 집계 REJECTED 제외, 재고 여유/부족/고갈 분류) 최종 확인
실패 시 어느 메뉴/단계에서 끊겼는지 정확히 보고하도록 지시.

**확인 체크리스트**
- [x] 전체 시나리오가 에러 없이 끝까지 도는지 — scenario-tester가 `app.run()` 단일 연속 세션으로 6개 메뉴 전부 통과 확인
- [x] 실패 시 어느 단계/모듈에서 문제인지 특정할 수 있는지 — 이번 실행에서는 실패 없이 전 단계 공식값(부족분 20, 실생산량 40, 총생산시간 80분 등)까지 정확히 일치

**compliance-reviewer 체크포인트**: ✅ PASS — 통합 계층 전체 배선(어댑터/서비스/스케줄러/큐 영속화/`_main_actions` 패치)이 문서화된 결정사항과 일치, 승인 확인(Y/N) 흐름 추가가 `approve()` 반환 형태나 대시보드/스케줄러에 영향 없음 확인, 6개 메뉴 모두 정상 연결. 점검 중 Step 2-7 체크박스 누락을 발견해 수정.

**scenario-tester 체크포인트**: ✅ PASS — 시료등록 → 주문접수 → 승인(부족분/실생산량 안내 + Y 재확인) → 생산완료 자동전이(재고 반영) → 출고 → 모니터링(REJECTED 제외, 재고 여유/부족/고갈)까지 하나의 연속 세션으로 검증, 공식값 전부 일치. Ctrl+C graceful shutdown도 기존 테스트로 재확인.

**추가 반영 사항**: 이번 스텝 점검 과정에서 회귀 테스트를 다수 보강했다 — 루트에 `tests/test_step3_e2e.py`(전체 생명주기 3-세션 시나리오를 영구 회귀 테스트로 고정), `tests/test_cross_tool_data_sharing.py`(dummy-data-generator/data-monitor 교차 검증을 스크래치 스크립트가 아닌 정식 테스트로 고정, REJECTED 케이스 포함). `console-mvc`에 경계값 테스트 보강(수율 정확히 1.0/0, 평균생산시간 0 이하 거부, 주문수량=재고 정확히 같을 때 승인/미리보기 "충분" 처리, 재고=수요 정확히 같을 때 "여유", 수요 0·재고 0도 "고갈", 이미 RELEASE된 주문 재출고 거부, 시료 검색 결과 없음). `[ACTION]` 커밋: console-mvc `4f41daf`, 루트 진행 중.

상태: ✅ 완료
