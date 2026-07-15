"""Tests for integration.production_dashboard — the enriched 생산라인
조회 display (order quantity, current stock, shortage-vs-current-stock,
actual production quantity, remaining time, and FIFO-projected
estimated completion time per job).

Decision (docs/DECISIONS.md, "생산라인 조회 화면의 '총생산시간' →
'남은시간'으로 교체"): "총생산시간" is a fixed per-job constant that never
changes across polls, which reads as "nothing is happening" to a human
watching the queue. "남은시간" (remaining minutes until estimated
completion) actually decreases each time it's polled, giving a
real-time feel; "예상완료시각" (an absolute target timestamp) is
correctly constant and stays.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from integration import bootstrap

bootstrap.ensure_module_paths()

from model.order import Order, OrderStatus
from model.production import ProductionJob, ProductionQueue
from model.repository import InMemoryOrderRepository, InMemorySampleRepository
from model.sample import Sample

from integration.production_dashboard import build_rows, render_rows
from integration.production_scheduler import ProductionScheduler


class FakeClock:
    def __init__(self, start: datetime) -> None:
        self._now = start

    def advance(self, **kwargs) -> None:
        self._now += timedelta(**kwargs)

    def __call__(self) -> datetime:
        return self._now


@pytest.fixture
def clock():
    return FakeClock(datetime(2026, 7, 15, 9, 0, 0))


def test_build_rows_empty_queue_returns_empty_list(clock):
    sample_repo = InMemorySampleRepository()
    order_repo = InMemoryOrderRepository()
    queue = ProductionQueue()
    scheduler = ProductionScheduler(queue, order_repo, sample_repo, clock=clock)

    assert build_rows(queue, order_repo, sample_repo, scheduler) == []


def test_build_rows_includes_order_quantity_stock_shortage_and_completion(clock):
    sample_repo = InMemorySampleRepository()
    order_repo = InMemoryOrderRepository()
    queue = ProductionQueue()

    sample_repo.add(Sample(id="S-001", name="웨이퍼", avg_production_time=2.0, yield_rate=0.5, stock=3))
    order = Order(
        order_id="ORD-20260715-0001",
        sample_id="S-001",
        customer_name="고객사",
        quantity=10,
        created_at="2026-07-15T09:00:00",
    )
    order.transition_to(OrderStatus.PRODUCING)
    order_repo.add(order)
    job = ProductionJob.from_shortage(
        order_id="ORD-20260715-0001", sample_id="S-001", shortage=7, yield_rate=0.5, avg_production_time=2.0
    )
    queue.enqueue(job)  # actual_quantity=14, total_time=28

    scheduler = ProductionScheduler(queue, order_repo, sample_repo, clock=clock)

    rows = build_rows(queue, order_repo, sample_repo, scheduler)

    assert len(rows) == 1
    row = rows[0]
    assert row["orderId"] == "ORD-20260715-0001"
    assert row["sampleId"] == "S-001"
    assert row["orderQuantity"] == 10
    assert row["stock"] == 3
    assert row["shortage"] == 7  # max(10 - 3, 0)
    assert row["actualQuantity"] == 14
    assert row["remainingMinutes"] == 28.0  # never polled yet -> full total_time remains
    assert row["estimatedCompletion"] == clock() + timedelta(minutes=28.0)


def test_build_rows_remaining_minutes_decreases_as_time_passes(clock):
    sample_repo = InMemorySampleRepository()
    order_repo = InMemoryOrderRepository()
    queue = ProductionQueue()

    sample_repo.add(Sample(id="S-001", name="웨이퍼", avg_production_time=1.0, yield_rate=1.0, stock=0))
    order = Order(
        order_id="ORD-20260715-0001",
        sample_id="S-001",
        customer_name="고객사",
        quantity=10,
        created_at="2026-07-15T09:00:00",
    )
    order.transition_to(OrderStatus.PRODUCING)
    order_repo.add(order)
    job = ProductionJob.from_shortage(
        order_id="ORD-20260715-0001", sample_id="S-001", shortage=10, yield_rate=1.0, avg_production_time=1.0
    )
    queue.enqueue(job)  # total_time = 10

    scheduler = ProductionScheduler(queue, order_repo, sample_repo, clock=clock)
    scheduler.check_and_complete()  # records start (t=0)

    first = build_rows(queue, order_repo, sample_repo, scheduler)[0]["remainingMinutes"]
    clock.advance(minutes=4)
    second = build_rows(queue, order_repo, sample_repo, scheduler)[0]["remainingMinutes"]

    assert first == 10.0
    assert second == 6.0
    assert second < first
    # estimatedCompletion must stay the SAME fixed target regardless of when polled
    rows_now = build_rows(queue, order_repo, sample_repo, scheduler)
    assert rows_now[0]["estimatedCompletion"] == clock() + timedelta(minutes=second)


def test_build_rows_shortage_clamped_to_zero_when_stock_already_sufficient(clock):
    """If stock has since risen (e.g. via partial-progress credit from an
    earlier poll) above the order quantity, shortage must not go negative.
    """
    sample_repo = InMemorySampleRepository()
    order_repo = InMemoryOrderRepository()
    queue = ProductionQueue()

    sample_repo.add(Sample(id="S-001", name="웨이퍼", avg_production_time=1.0, yield_rate=1.0, stock=50))
    order = Order(
        order_id="ORD-20260715-0001",
        sample_id="S-001",
        customer_name="고객사",
        quantity=10,
        created_at="2026-07-15T09:00:00",
    )
    order.transition_to(OrderStatus.PRODUCING)
    order_repo.add(order)
    job = ProductionJob.from_shortage(
        order_id="ORD-20260715-0001", sample_id="S-001", shortage=10, yield_rate=1.0, avg_production_time=1.0
    )
    queue.enqueue(job)

    scheduler = ProductionScheduler(queue, order_repo, sample_repo, clock=clock)

    rows = build_rows(queue, order_repo, sample_repo, scheduler)

    assert rows[0]["shortage"] == 0


def test_build_rows_lists_current_then_pending_in_fifo_order(clock):
    sample_repo = InMemorySampleRepository()
    order_repo = InMemoryOrderRepository()
    queue = ProductionQueue()

    sample_repo.add(Sample(id="S-001", name="웨이퍼", avg_production_time=1.0, yield_rate=1.0, stock=0))
    for i in (1, 2):
        order = Order(
            order_id=f"ORD-20260715-000{i}",
            sample_id="S-001",
            customer_name="고객사",
            quantity=5,
            created_at="2026-07-15T09:00:00",
        )
        order.transition_to(OrderStatus.PRODUCING)
        order_repo.add(order)
        job = ProductionJob.from_shortage(
            order_id=f"ORD-20260715-000{i}", sample_id="S-001", shortage=5, yield_rate=1.0, avg_production_time=1.0
        )
        queue.enqueue(job)

    scheduler = ProductionScheduler(queue, order_repo, sample_repo, clock=clock)

    rows = build_rows(queue, order_repo, sample_repo, scheduler)

    assert [r["orderId"] for r in rows] == ["ORD-20260715-0001", "ORD-20260715-0002"]
    # job 2 (pending) completes after job 1 (current) finishes
    assert rows[1]["estimatedCompletion"] > rows[0]["estimatedCompletion"]


def test_render_rows_empty_queue_shows_message():
    assert "비어" in render_rows([])


def test_render_rows_includes_all_fields_for_each_row():
    row = {
        "orderId": "ORD-20260715-0001",
        "sampleId": "S-001",
        "orderQuantity": 10,
        "stock": 3,
        "shortage": 7,
        "actualQuantity": 14,
        "remainingMinutes": 12.0,
        "estimatedCompletion": datetime(2026, 7, 15, 9, 28, 0),
    }

    output = render_rows([row])

    assert "ORD-20260715-0001" in output
    assert "S-001" in output
    assert "10" in output
    assert "14" in output
    assert "12.0" in output
    assert "2026-07-15" in output
