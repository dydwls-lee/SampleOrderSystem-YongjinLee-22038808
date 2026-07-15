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
    return tmp_path / "samples.json", tmp_path / "orders.json"


def test_build_app_persists_samples_through_json_backed_adapter(paths):
    sample_path, order_path = paths
    app = build_app(sample_path=sample_path, order_path=order_path)

    app.sample_controller.register("S-001", "웨이퍼", 1.0, 0.9)

    assert sample_path.exists()
    reloaded = DpSampleRepository(path=sample_path).find_by_id("S-001")
    assert reloaded is not None
    assert reloaded.name == "웨이퍼"


def test_build_app_routes_order_placement_through_referential_integrity_check(paths):
    sample_path, order_path = paths
    app = build_app(sample_path=sample_path, order_path=order_path)

    with pytest.raises(UnknownSampleError):
        app.order_controller.place_order("S-999", "고객사", 5)

    # nothing should have been persisted
    assert DpOrderRepository(path=order_path).find_all() == []


def test_build_app_order_placement_succeeds_for_known_sample_and_persists(paths):
    sample_path, order_path = paths
    app = build_app(sample_path=sample_path, order_path=order_path)
    app.sample_controller.register("S-001", "웨이퍼", 1.0, 0.9)

    result = app.order_controller.place_order("S-001", "고객사", 5)

    assert result["status"] == OrderStatus.RESERVED.value
    persisted = DpOrderRepository(path=order_path).find_all()
    assert len(persisted) == 1
    assert persisted[0].sample_id == "S-001"


def test_history_controller_reads_through_json_backed_adapter_including_rejected(paths):
    sample_path, order_path = paths
    app = build_app(sample_path=sample_path, order_path=order_path)

    app.sample_controller.register("S-001", "웨이퍼", 1.0, 0.9)
    order = app.order_controller.place_order("S-001", "고객사", 5)
    app.approval_controller.reject(order["orderId"])

    # Independently confirm the rejection actually persisted through the
    # real JSON-backed repository (not some in-memory stand-in).
    persisted = DpOrderRepository(path=order_path).find_all()
    assert persisted[0].status == "REJECTED"

    # app.history_controller must read through the SAME adapter/path, not
    # the in-memory repository App.__init__ constructs by default.
    history = app.history_controller.list_all()
    assert len(history) == 1
    assert history[0]["status"] == "REJECTED"

    rejected_only = app.history_controller.list_by_status("REJECTED")
    assert len(rejected_only) == 1


def test_entering_production_menu_polls_scheduler_and_completes_finished_job(paths):
    sample_path, order_path = paths
    clock = FakeClock(datetime(2026, 7, 15, 9, 0, 0))
    io = ScriptedConsoleIO(["0", "0"])  # back out of the production-line submenu each time it's entered
    app = build_app(io=io, clock=clock, sample_path=sample_path, order_path=order_path)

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
