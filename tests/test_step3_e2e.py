"""Step 3 full end-to-end regression: one continuous session driving the
REAL `app.run()` dispatch path through all 6 main menus in sequence —
시료 등록 -> 주문 접수 -> 승인(재고부족 유도, 부족분 안내+재확인 포함) ->
생산완료 대기(자동 전이) -> 출고 -> 모니터링 확인.

This intentionally never calls internal controller/menu methods directly
(e.g. `app._production_menu()`) — only `app.run()` — because a prior bug
in this project (see app_wiring.py's `_main_actions` comment) was only
reachable through the real dispatch path and was missed by tests that
called patched menu methods directly.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from integration import bootstrap

bootstrap.ensure_module_paths()

from data_persistence.order_repository import OrderRepository as DpOrderRepository  # noqa: E402
from model.order import OrderStatus  # noqa: E402
from view.console_io import ConsoleIO  # noqa: E402

from integration.app_wiring import build_app  # noqa: E402


class ScriptedConsoleIO(ConsoleIO):
    def __init__(self, answers: list[str]) -> None:
        self._answers = iter(answers)
        self.shown: list[str] = []
        super().__init__(print_func=self.shown.append, input_func=lambda _msg: next(self._answers))


class FakeClock:
    def __init__(self, start: datetime) -> None:
        self._now = start

    def advance(self, **kwargs) -> None:
        self._now += timedelta(**kwargs)

    def __call__(self) -> datetime:
        return self._now


def test_full_lifecycle_through_all_six_menus_in_one_continuous_session(tmp_path):
    sample_path = tmp_path / "samples.json"
    order_path = tmp_path / "orders.json"
    production_queue_path = tmp_path / "production_queue.json"
    clock = FakeClock(datetime(2026, 4, 16, 9, 0, 0))

    # Session 1: register a sample, place an order that will require
    # production (stock 0 < quantity 10), approve it (shortage=10,
    # yield=0.5 -> actual_quantity=20, total_time=2.0*20=40), and check
    # the production menu shows it still in progress (0 minutes elapsed).
    io = ScriptedConsoleIO(
        [
            "1", "1", "S-001", "웨이퍼", "2.0", "0.5", "0",  # 시료 등록
            "2", "1", "S-001", "고객사", "10", "0",  # 주문 접수 (RESERVED)
            "3", "2", "ORD-20260416-0001", "Y", "0",  # 승인 -> 부족분 안내 -> Y -> PRODUCING
            "5", "1", "0",  # 생산라인 조회 (아직 진행 중)
            "0",
        ]
    )
    app = build_app(io=io, clock=clock, sample_path=sample_path, order_path=order_path, production_queue_path=production_queue_path)
    app.run()

    shown = "\n".join(io.shown)
    assert "부족분 10" in shown and "실생산량 20" in shown  # 승인 시 안내 문구
    order = DpOrderRepository(path=order_path).find_all()[0]
    assert order.status == OrderStatus.PRODUCING.value
    assert len(app.production_queue) == 1

    # Session 2 (new App instance, simulating re-opening the app after
    # enough time has passed): entering the production menu polls the
    # scheduler and completes the job, crediting stock.
    clock.advance(minutes=40)
    io2 = ScriptedConsoleIO(["5", "1", "0", "0"])
    app2 = build_app(io=io2, clock=clock, sample_path=sample_path, order_path=order_path, production_queue_path=production_queue_path)
    app2.run()

    order = DpOrderRepository(path=order_path).find_all()[0]
    assert order.status == OrderStatus.CONFIRMED.value
    assert len(app2.production_queue) == 0
    assert app2.sample_repo.get("S-001").stock == 10  # 20(actual) - 10(order qty)

    # Session 3: release the now-CONFIRMED order, then verify monitoring
    # reflects the final state (RELEASE count = 1, no REJECTED shown,
    # stock now 여유 since demand dropped to 0).
    io3 = ScriptedConsoleIO(
        [
            "6", "1", "2", "ORD-20260416-0001", "0",  # 출고 처리
            "4", "1", "0",  # 모니터링: 상태별 주문 수
            "4", "2", "0",  # 모니터링: 재고 현황
            "0",
        ]
    )
    app3 = build_app(io=io3, clock=clock, sample_path=sample_path, order_path=order_path, production_queue_path=production_queue_path)
    app3.run()

    order = DpOrderRepository(path=order_path).find_all()[0]
    assert order.status == OrderStatus.RELEASE.value

    shown3 = "\n".join(io3.shown)
    assert "RELEASE: 1" in shown3
    assert "REJECTED:" not in shown3
    assert "여유" in shown3  # stock=10, no outstanding demand left
