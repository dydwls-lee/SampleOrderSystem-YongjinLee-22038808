# 개발 결정 기록 (Decision Log)

이 문서는 개발 과정에서 사람 파트너(프로젝트 오너)의 판단이 필요했던 사항과 그 결정 내용을 시간순으로 기록한다. `docs-checker`/`main` 에이전트나 `test-reviewer`/`compliance-reviewer`가 발견한 이슈 중, 문서만으로 답이 정해지지 않아 사람이 개입해 결론을 낸 것들이 대상이다.

## 사용 방법

- 에이전트가 사람의 판단이 필요한 이슈를 발견하면 "대기 중" 섹션에 항목을 추가한다.
- 사람 파트너가 결정하면 "결정 완료" 섹션으로 옮기고 날짜·결정 내용·근거를 남긴다.
- 결정이 `docs/PRD.md`, `docs/SCHEMA.md` 등 다른 문서의 변경을 요구하면 해당 문서도 함께 갱신하고, 이 로그에 어떤 문서를 고쳤는지 남긴다.

---

## 대기 중 (Pending)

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
- **결정**: (대기 중)

### [2026-07-15] 생산 완료(PRODUCING → CONFIRMED) 전이의 담당 모듈 미정

- **배경**: `console-mvc`의 모델 레벨(`model/order.py`)에는 이 전이가 구현/테스트되어 있으나, 4개 모듈 어떤 PRD에도 이 전이를 트리거하는 메뉴/액션이 할당되어 있지 않음. `console-mvc`의 "생산라인 조회" 메뉴는 PRD상 명시적으로 읽기 전용.
- **선택지**: `console-mvc`의 "생산라인 조회" 메뉴를 확장해 완료 처리 액션을 추가하거나, 별도 자동화 로직(생산 큐 완료 시 자동 전이)으로 처리.
- **결정**: (대기 중)

### [2026-07-15] data-persistence 기본 저장 경로가 CWD 상대경로

- **배경**: `SampleRepository.DEFAULT_PATH` / `OrderRepository.DEFAULT_PATH`가 `data/samples.json` / `data/orders.json`로, 프로세스의 현재 작업 디렉토리 기준 상대경로. 4개 모듈이 각각 다른 작업 디렉토리에서 실행되면 서로 다른 물리적 위치에 조용히 쓰고 읽게 되어 통합 시 데이터가 공유되지 않을 위험.
- **선택지**: `integration-builder` 단계에서 절대경로 또는 저장소 루트 기준 고정 경로로 wiring.
- **결정**: (대기 중)

### [2026-07-15] Order.sampleId 참조 무결성 검증 주체 미지정

- **배경**: `docs/SCHEMA.md` L32는 "참조 무결성 필수"라고만 되어 있고 어느 모듈이 실제 검증(reject)을 수행하는지 명시하지 않음. `data-persistence`는 저장 계층 설계상 이 검증을 하지 않으며 PRD 범위 밖. `console-mvc`(주문 생성 UI)가 자연스러운 후보이나 문서상 명시적 할당 없음.
- **선택지**: `console-mvc`가 주문 생성 시 sampleId 존재 여부를 검증하도록 책임을 명시하고, `docs/SCHEMA.md`에 담당 모듈을 명기.
- **결정**: (대기 중)

---

## 결정 완료 (Resolved)

_(아직 없음)_
