"""Tests for integration.app_wiring.build_app.

Verifies that:
- the App instance returned actually persists through the JSON-backed
  adapters (not the in-memory stand-ins App builds internally by default)
- the '시료 주문' menu path (app.order_controller.place_order) is routed
  through OrderCreationService, so unknown sampleIds are rejected before
  ever reaching the real OrderController/repository
- entering the production-line or monitoring menu polls the production
  scheduler once (the documented v1 hook point), completing any job
  whose time has elapsed
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from integration import bootstrap

bootstrap.ensure_module_paths()

from data_persistence.order_repository import OrderRepository as DpOrderRepository
from data_persistence.sample_repository import SampleRepository as DpSampleRepository
from model.order import OrderStatus
from view.console_io import ConsoleIO

from integration.app_wiring import build_app
from integration.order_service import UnknownSampleError


class ScriptedConsoleIO(ConsoleIO):
    """Feeds a fixed sequence of prompt() answers; records show()/show_error() output."""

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


@pytest.fixture
def paths(tmp_path):
    return tmp_path / "samples.json", tmp_path / "orders.json", tmp_path / "production_queue.json"


def test_build_app_persists_samples_through_json_backed_adapter(paths):
    sample_path, order_path, production_queue_path = paths
    app = build_app(sample_path=sample_path, order_path=order_path, production_queue_path=production_queue_path)

    app.sample_controller.register("S-001", "웨이퍼", 1.0, 0.9)

    assert sample_path.exists()
    reloaded = DpSampleRepository(path=sample_path).find_by_id("S-001")
    assert reloaded is not None
    assert reloaded.name == "웨이퍼"


def test_build_app_routes_order_placement_through_referential_integrity_check(paths):
    sample_path, order_path, production_queue_path = paths
    app = build_app(sample_path=sample_path, order_path=order_path, production_queue_path=production_queue_path)

    with pytest.raises(UnknownSampleError):
        app.order_controller.place_order("S-999", "고객사", 5)

    # nothing should have been persisted
    assert DpOrderRepository(path=order_path).find_all() == []


def test_build_app_order_placement_succeeds_for_known_sample_and_persists(paths):
    sample_path, order_path, production_queue_path = paths
    app = build_app(sample_path=sample_path, order_path=order_path, production_queue_path=production_queue_path)
    app.sample_controller.register("S-001", "웨이퍼", 1.0, 0.9)

    result = app.order_controller.place_order("S-001", "고객사", 5)

    assert result["status"] == OrderStatus.RESERVED.value
    persisted = DpOrderRepository(path=order_path).find_all()
    assert len(persisted) == 1
    assert persisted[0].sample_id == "S-001"


def test_history_controller_reads_through_json_backed_adapter_including_rejected(paths):
    sample_path, order_path, production_queue_path = paths
    app = build_app(sample_path=sample_path, order_path=order_path, production_queue_path=production_queue_path)

    app.sample_controller.register("S-001", "웨이퍼", 1.0, 0.9)
    order = app.order_controller.place_order("S-001", "고객사", 5)
    app.approval_controller.reject(order["orderId"])

    # Independently confirm the rejection actually persisted through the
    # real JSON-backed repository (not some in-memory stand-in).
    persisted = DpOrderRepository(path=order_path).find_all()
    assert persisted[0].status == "REJECTED"

    # app.history_controller (surfaced as "전체 주문 조회" under the 시료
    # 주문 menu) must read through the SAME adapter/path, not the
    # in-memory repository App.__init__ constructs by default.
    history = app.history_controller.list_all()
    assert len(history) == 1
    assert history[0]["status"] == "REJECTED"


def test_approval_menu_shortage_confirmation_routes_through_the_wired_facade(paths):
    """Regression test for the console-mvc "재고 부족 부족분/실생산량 안내 +
    재확인" feature (docs/DECISIONS.md): drives the REAL `app.run()`
    dispatch path (main menu "3" -> approve "2") through the wired
    `_ApprovalControllerFacade`, confirming `preview_approval()` is
    reachable end-to-end and the Y/N confirmation still results in the
    same PRODUCING transition + queue enqueue as approve() alone.
    """
    sample_path, order_path, production_queue_path = paths
    clock = FakeClock(datetime(2026, 4, 16, 9, 0, 0))
    io = ScriptedConsoleIO(
        ["1", "1", "S-001", "웨이퍼", "1.0", "0.9", "0",  # 시료 등록
         "2", "1", "S-001", "고객사", "10", "0",  # 주문 접수 (재고 0 -> 전량 부족)
         "3", "2", "ORD-20260416-0001", "Y", "0",  # 승인 -> 부족분 안내 -> Y
         "0"]
    )
    app = build_app(io=io, clock=clock, sample_path=sample_path, order_path=order_path, production_queue_path=production_queue_path)

    app.run()

    shown = "\n".join(io.shown)
    assert "부족분 10" in shown
    assert "실생산량 12" in shown  # ceil(10/0.9) = 12
    updated_order = DpOrderRepository(path=order_path).find_all()[0]
    assert updated_order.status == OrderStatus.PRODUCING.value
    assert len(app.production_queue) == 1


def test_main_menu_dispatch_uses_the_patched_production_and_monitor_menus(paths):
    """Regression test for a real bug found via manual QA: `App.__init__`
    builds `self._main_actions = {"5": self._production_menu, ...}`,
    capturing the BOUND METHOD REFERENCE at that point in time. Later
    reassigning the instance attribute `app._production_menu = ...` (as
    `_hook_scheduler_into_menus` does) does NOT retroactively update
    `_main_actions["5"]`, which still holds the OLD reference — so the
    real menu dispatch path (`App.run()`, which looks up actions via
    `_main_actions`) silently kept running console-mvc's original
    menu/formatters, showing "총생산시간" instead of "남은시간", even
    though calling `app._production_menu()` directly (as other tests in
    this file do) picked up the patched version and looked correct.

    This test drives the REAL entry point (`app.run()`), not a direct
    method call, to make sure this class of bug can't silently reappear.
    """
    sample_path, order_path, production_queue_path = paths
    io = ScriptedConsoleIO(["5", "1", "0", "0"])  # main menu -> production menu -> detail -> back -> back
    app = build_app(io=io, sample_path=sample_path, order_path=order_path, production_queue_path=production_queue_path)

    app.sample_controller.register("S-001", "웨이퍼", 1.0, 0.9)
    order = app.order_controller.place_order("S-001", "고객사", 5)
    app.approval_controller.approve(order["orderId"])

    app.run()  # the actual public entry point, not app._production_menu() directly

    shown = "\n".join(io.shown)
    assert "(상세)" in shown  # the patched menu's prompt text
    assert "남은시간" in shown
    assert "총생산시간" not in shown


def test_entering_production_menu_polls_scheduler_and_completes_finished_job(paths):
    sample_path, order_path, production_queue_path = paths
    clock = FakeClock(datetime(2026, 7, 15, 9, 0, 0))
    io = ScriptedConsoleIO(["0", "0"])  # back out of the production-line submenu each time it's entered
    app = build_app(io=io, clock=clock, sample_path=sample_path, order_path=order_path, production_queue_path=production_queue_path)

    # Set up: register a sample with 0 stock, place + approve an order so
    # it lands in the production queue (PRODUCING).
    app.sample_controller.register("S-001", "웨이퍼", 1.0, 0.9)
    order = app.order_controller.place_order("S-001", "고객사", 10)
    approval_result = app.approval_controller.approve(order["orderId"])
    assert approval_result["status"] == OrderStatus.PRODUCING.value
    job = approval_result["job"]

    # First interaction with the production menu just records the start time.
    app._production_menu()
    assert len(app.production_queue) == 1

    # Advance past total_time and interact with the menu again -> completed.
    clock.advance(minutes=job.total_time)
    app._production_menu()

    assert len(app.production_queue) == 0
    updated_order = app.order_repo.get(order["orderId"])
    assert updated_order.status == OrderStatus.CONFIRMED


def test_production_menu_detail_view_shows_order_quantity_stock_shortage_and_completion(paths):
    sample_path, order_path, production_queue_path = paths
    clock = FakeClock(datetime(2026, 7, 15, 9, 0, 0))
    io = ScriptedConsoleIO(["1", "0", "0"])  # view detail, back out, back out
    app = build_app(io=io, clock=clock, sample_path=sample_path, order_path=order_path, production_queue_path=production_queue_path)

    app.sample_controller.register("S-001", "웨이퍼", 2.0, 0.5)
    order = app.order_controller.place_order("S-001", "고객사", 10)
    approval_result = app.approval_controller.approve(order["orderId"])
    assert approval_result["status"] == OrderStatus.PRODUCING.value
    # shortage=10, yield=0.5 -> actual_quantity=20, total_time=2.0*20=40

    app._production_menu()  # choice "1" renders the detail view

    shown = "\n".join(io.shown)
    assert order["orderId"] in shown
    assert "S-001" in shown
    assert "10" in shown  # 주문량
    assert "0" in shown  # 재고 (stock=0)
    assert "20" in shown  # 실생산량
    assert "40.0" in shown  # 남은시간(분) -- first poll, cursor just set, nothing elapsed yet
    # estimated completion is total_time minutes from clock() since this is
    # the first poll (no cursor yet) -> assumes starting now
    expected_completion = clock() + timedelta(minutes=40.0)
    assert expected_completion.strftime("%Y-%m-%d %H:%M") in shown


def test_later_order_skips_production_if_stock_replenished_by_real_partial_progress(paths):
    """Regression scenario requested by the human partner:

    Sample: yield=0.8, stock=0.
    Order 1 (qty=100) approved while stock=0 -> shortage=100 -> actual_quantity
    = ceil(100/0.8) = 125 (NOT the "157" mentioned when this scenario was
    first requested verbally -- 157 does not match the actual formula for
    these numbers; ceil(100/0.8) is exactly 125, so this test asserts the
    mathematically correct value rather than the misremembered one).

    avg_time=1.0 -> total_time=125 minutes for job 1. "시간이 지나 30개 생산"
    is now exercised via the REAL time-proportional partial-progress
    feature (integration/production_scheduler.py): after 30 of 125
    minutes elapse, floor(30/125*125)=30 units are genuinely credited to
    stock by the scheduler itself (no manual stock injection). Order 2
    (qty=10) is then approved against that real stock (30 >= 10) and must
    go straight to CONFIRMED without enqueuing its own production job --
    order 1's job is untouched and only fully completes once its own
    total_time elapses, crediting only the remaining (not yet credited)
    units at that point.
    """
    sample_path, order_path, production_queue_path = paths
    clock = FakeClock(datetime(2026, 7, 15, 9, 0, 0))
    app = build_app(clock=clock, sample_path=sample_path, order_path=order_path, production_queue_path=production_queue_path)

    app.sample_controller.register("S-001", "웨이퍼", 1.0, 0.8)  # avg_time=1.0, yield=0.8, stock=0

    order1 = app.order_controller.place_order("S-001", "고객사1", 100)
    order2 = app.order_controller.place_order("S-001", "고객사2", 10)

    approval1 = app.approval_controller.approve(order1["orderId"])
    assert approval1["status"] == OrderStatus.PRODUCING.value
    job1 = approval1["job"]
    assert job1.actual_quantity == 125  # ceil(100/0.8), not the misremembered 157
    assert job1.total_time == 125.0  # avg_time(1.0) * actual_quantity(125)
    assert len(app.production_queue) == 1

    app.production_scheduler.check_and_complete()  # first observation, records start (t=0)
    clock.advance(minutes=30)  # "시간이 지나 30개 생산"
    app.production_scheduler.check_and_complete()  # real partial credit: floor(30/125*125)=30
    assert app.sample_repo.get("S-001").stock == 30
    assert len(app.production_queue) == 1  # job 1 still in progress, not completed early

    approval2 = app.approval_controller.approve(order2["orderId"])
    assert approval2["status"] == OrderStatus.CONFIRMED.value  # sufficient stock, no production needed
    assert app.sample_repo.get("S-001").stock == 20  # 30 - 10
    assert len(app.production_queue) == 1  # order 1's job is untouched, still queued

    # Advance the remaining time until order 1's job fully finishes; order
    # 2's approval must not have disturbed the scheduler's tracking of it.
    clock.advance(minutes=job1.total_time - 30)  # 125 - 30 = 95 more minutes
    completed = app.production_scheduler.check_and_complete()

    assert len(completed) == 1
    assert completed[0]["orderId"] == order1["orderId"]
    assert len(app.production_queue) == 0
    assert app.order_repo.get(order1["orderId"]).status == OrderStatus.CONFIRMED
    # remaining 95 units credited (125 - 30 already credited) - order1.quantity(100)
    # net: 20 + 95 - 100 = 15
    assert app.sample_repo.get("S-001").stock == 15
