"""Tests for integration.production_scheduler — automatic
PRODUCING -> CONFIRMED transition.

Decision (docs/DECISIONS.md, "생산완료(PRODUCING -> CONFIRMED) 트리거 방식",
option B): the integration layer records the wall-clock moment a queue's
current() job is first observed, and on each subsequent poll (driven by
user interaction, not a background thread/process — console-mvc has
none) completes the job once elapsed minutes reach `job.total_time`.

All tests use an injectable fake clock instead of real datetime.now(),
so elapsed time can be controlled deterministically.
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

from integration.production_queue_repository import ProductionQueueRepository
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


@pytest.fixture
def wiring(clock):
    sample_repo = InMemorySampleRepository()
    order_repo = InMemoryOrderRepository()
    queue = ProductionQueue()

    sample_repo.add(Sample(id="S-001", name="웨이퍼", avg_production_time=2.0, yield_rate=0.5, stock=0))
    order = Order(
        order_id="ORD-20260715-0001",
        sample_id="S-001",
        customer_name="고객사",
        quantity=10,
        created_at="2026-07-15T09:00:00",
    )
    order.transition_to(OrderStatus.PRODUCING)
    order_repo.add(order)

    # shortage=10, yield=0.5 -> actual_quantity=ceil(10/0.5)=20, total_time=2*20=40min
    job = ProductionJob.from_shortage(
        order_id="ORD-20260715-0001",
        sample_id="S-001",
        shortage=10,
        yield_rate=0.5,
        avg_production_time=2.0,
    )
    queue.enqueue(job)

    scheduler = ProductionScheduler(queue, order_repo, sample_repo, clock=clock)
    return scheduler, queue, order_repo, sample_repo, job


def test_first_poll_only_records_start_time_and_does_not_complete(wiring):
    scheduler, queue, order_repo, sample_repo, job = wiring

    completed = scheduler.check_and_complete()

    assert completed == []
    assert len(queue) == 1
    assert order_repo.get("ORD-20260715-0001").status == OrderStatus.PRODUCING


def test_poll_before_total_time_elapsed_does_not_complete(wiring, clock):
    scheduler, queue, order_repo, sample_repo, job = wiring

    scheduler.check_and_complete()  # records start
    clock.advance(minutes=39)
    completed = scheduler.check_and_complete()

    assert completed == []
    assert len(queue) == 1


def test_poll_after_total_time_elapsed_completes_job(wiring, clock):
    scheduler, queue, order_repo, sample_repo, job = wiring

    scheduler.check_and_complete()  # records start (t=0)
    clock.advance(minutes=40)  # exactly total_time
    completed = scheduler.check_and_complete()

    assert len(completed) == 1
    assert completed[0]["orderId"] == "ORD-20260715-0001"
    assert len(queue) == 0

    order = order_repo.get("ORD-20260715-0001")
    assert order.status == OrderStatus.CONFIRMED

    sample = sample_repo.get("S-001")
    # net effect: stock += actual_quantity(20) - order.quantity(10) == +10
    assert sample.stock == 10


def test_partial_progress_credits_stock_proportionally_before_completion(wiring, clock):
    """job: actual_quantity=20, total_time=40 (from the `wiring` fixture).

    At elapsed=10min (1/4 of total_time), 1/4 of 20 units = 5 should be
    credited to stock. At elapsed=20min (1/2), 10 units total should be
    credited (5 more added on top of the first 5). The order must remain
    PRODUCING and the job must remain queued until total_time fully
    elapses — partial credit does not complete the job early.
    """
    scheduler, queue, order_repo, sample_repo, job = wiring

    scheduler.check_and_complete()  # first observation, records start, no credit yet
    assert sample_repo.get("S-001").stock == 0

    clock.advance(minutes=10)  # 1/4 of total_time(40)
    completed = scheduler.check_and_complete()
    assert completed == []
    assert sample_repo.get("S-001").stock == 5  # floor(10/40*20) = 5
    assert len(queue) == 1
    assert order_repo.get("ORD-20260715-0001").status == OrderStatus.PRODUCING

    clock.advance(minutes=10)  # elapsed=20, 1/2 of total_time
    completed = scheduler.check_and_complete()
    assert completed == []
    assert sample_repo.get("S-001").stock == 10  # floor(20/40*20) = 10
    assert len(queue) == 1


def test_partial_progress_does_not_double_credit_at_final_completion(wiring, clock):
    """After partial credits bring stock to 10 (out of actual_quantity=20),
    completion must only add the REMAINING 10 units (not all 20 again),
    then deduct the order quantity(10) as usual. Net stock after
    completion must equal the same total as if no partial crediting had
    happened at all: 0 + actual_quantity(20) - order.quantity(10) = 10.
    """
    scheduler, queue, order_repo, sample_repo, job = wiring

    scheduler.check_and_complete()  # records start
    clock.advance(minutes=20)  # halfway: credits 10 units
    scheduler.check_and_complete()
    assert sample_repo.get("S-001").stock == 10

    clock.advance(minutes=20)  # total elapsed = 40 = total_time -> full completion
    completed = scheduler.check_and_complete()

    assert len(completed) == 1
    assert len(queue) == 0
    assert order_repo.get("ORD-20260715-0001").status == OrderStatus.CONFIRMED
    # remaining 10 units credited (20 total - 10 already credited), then -10 for the order
    assert sample_repo.get("S-001").stock == 10


def test_partial_progress_resets_for_the_next_job_in_queue(clock):
    """Once one job completes and the next becomes current, its partial
    progress must start fresh from 0 -- not inherit the previous job's
    credited-units count.
    """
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
            order_id=f"ORD-20260715-000{i}",
            sample_id="S-001",
            shortage=5,
            yield_rate=1.0,
            avg_production_time=1.0,
        )
        queue.enqueue(job)  # total_time = 5 minutes each

    scheduler = ProductionScheduler(queue, order_repo, sample_repo, clock=clock)

    scheduler.check_and_complete()  # records start for job1
    clock.advance(minutes=5)  # completes job1 exactly, job2 becomes current with 0 elapsed
    scheduler.check_and_complete()
    assert order_repo.get("ORD-20260715-0001").status == OrderStatus.CONFIRMED
    stock_after_job1 = sample_repo.get("S-001").stock

    clock.advance(minutes=2)  # 2/5 of job2's total_time(5) -> 2 units, not inherited from job1
    scheduler.check_and_complete()
    assert sample_repo.get("S-001").stock == stock_after_job1 + 2


def test_completing_multiple_finished_jobs_in_one_poll(clock):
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
            order_id=f"ORD-20260715-000{i}",
            sample_id="S-001",
            shortage=5,
            yield_rate=1.0,
            avg_production_time=1.0,
        )
        queue.enqueue(job)  # total_time = 5 minutes each

    scheduler = ProductionScheduler(queue, order_repo, sample_repo, clock=clock)

    scheduler.check_and_complete()  # records start for job 1 only
    # let enough time pass to finish job 1 (5min) and then, once job 2
    # becomes current and its own start is recorded, also job 2 (5min more)
    clock.advance(minutes=5)
    scheduler.check_and_complete()  # completes job1, records start for job2 in same poll
    clock.advance(minutes=5)
    completed = scheduler.check_and_complete()  # completes job2

    assert completed[0]["orderId"] == "ORD-20260715-0002"
    assert len(queue) == 0
    assert order_repo.get("ORD-20260715-0001").status == OrderStatus.CONFIRMED
    assert order_repo.get("ORD-20260715-0002").status == OrderStatus.CONFIRMED


def test_long_idle_catches_up_multiple_backlogged_jobs_in_a_single_poll(clock):
    """A single poll after a long idle period must complete every job that
    would have finished by now, back-to-back, in one call — not just the
    first one, with later jobs waiting for their own fresh total_time
    starting from "now" (that would silently disagree with how a single
    real production line processes a backlog).
    """
    sample_repo = InMemorySampleRepository()
    order_repo = InMemoryOrderRepository()
    queue = ProductionQueue()

    sample_repo.add(Sample(id="S-001", name="웨이퍼", avg_production_time=1.0, yield_rate=1.0, stock=0))

    for i in (1, 2, 3):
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
            order_id=f"ORD-20260715-000{i}",
            sample_id="S-001",
            shortage=5,
            yield_rate=1.0,
            avg_production_time=1.0,
        )
        queue.enqueue(job)  # total_time = 5 minutes each, 15 minutes total

    scheduler = ProductionScheduler(queue, order_repo, sample_repo, clock=clock)

    scheduler.check_and_complete()  # records start for job 1 only
    clock.advance(minutes=30)  # long idle: far more than enough for all 3 jobs
    completed = scheduler.check_and_complete()

    assert [c["orderId"] for c in completed] == [
        "ORD-20260715-0001",
        "ORD-20260715-0002",
        "ORD-20260715-0003",
    ]
    assert len(queue) == 0
    for i in (1, 2, 3):
        assert order_repo.get(f"ORD-20260715-000{i}").status == OrderStatus.CONFIRMED


def test_no_current_job_is_a_no_op(clock):
    sample_repo = InMemorySampleRepository()
    order_repo = InMemoryOrderRepository()
    queue = ProductionQueue()
    scheduler = ProductionScheduler(queue, order_repo, sample_repo, clock=clock)

    assert scheduler.check_and_complete() == []


def test_now_returns_the_injected_clocks_current_time(wiring, clock):
    scheduler, queue, order_repo, sample_repo, job = wiring

    assert scheduler.now() == clock()

    clock.advance(minutes=5)
    assert scheduler.now() == clock()


def test_estimated_completion_times_empty_queue_returns_empty_dict(wiring, clock):
    scheduler, queue, order_repo, sample_repo, job = wiring
    queue.complete_current()  # empty it out (bypassing the scheduler for setup)

    assert scheduler.estimated_completion_times() == {}


def test_estimated_completion_times_before_any_poll_assumes_starting_now(wiring, clock):
    """If check_and_complete() was never called, there's no cursor yet, so
    the estimate assumes the job starts right now (full total_time remains).
    """
    scheduler, queue, order_repo, sample_repo, job = wiring

    times = scheduler.estimated_completion_times()

    assert times == {"ORD-20260715-0001": clock() + timedelta(minutes=job.total_time)}


def test_estimated_completion_times_reflects_elapsed_time_for_current_job(wiring, clock):
    scheduler, queue, order_repo, sample_repo, job = wiring

    scheduler.check_and_complete()  # records start (t=0)
    clock.advance(minutes=15)  # 15 of 40 minutes elapsed, 25 remain

    times = scheduler.estimated_completion_times()

    assert times == {"ORD-20260715-0001": clock() + timedelta(minutes=25)}


def test_estimated_completion_times_accumulates_for_pending_jobs_fifo(clock):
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
            order_id=f"ORD-20260715-000{i}",
            sample_id="S-001",
            shortage=5,
            yield_rate=1.0,
            avg_production_time=1.0,
        )
        queue.enqueue(job)  # total_time = 5 minutes each

    scheduler = ProductionScheduler(queue, order_repo, sample_repo, clock=clock)
    scheduler.check_and_complete()  # records start for job 1 (t=0), 5 min remain
    clock.advance(minutes=2)  # 2 of 5 minutes elapsed for job 1, 3 remain

    times = scheduler.estimated_completion_times()

    job1_completion = clock() + timedelta(minutes=3)
    job2_completion = job1_completion + timedelta(minutes=5)  # starts right after job 1 finishes
    assert times == {
        "ORD-20260715-0001": job1_completion,
        "ORD-20260715-0002": job2_completion,
    }


def test_sync_is_a_no_op_without_a_queue_repository(wiring):
    scheduler, queue, order_repo, sample_repo, job = wiring
    scheduler.sync()  # must not raise


def test_sync_persists_current_queue_and_cursor_state(wiring, clock, tmp_path):
    scheduler, queue, order_repo, sample_repo, job = wiring
    repo = ProductionQueueRepository(path=tmp_path / "production_queue.json")
    scheduler._queue_repository = repo  # attach after construction, as app_wiring will

    scheduler.check_and_complete()  # records start (t=0)
    scheduler.sync()

    jobs, cursor, credited_units = repo.load_snapshot()
    assert [j.order_id for j in jobs] == ["ORD-20260715-0001"]
    assert cursor == clock()
    assert credited_units == 0


def test_check_and_complete_auto_syncs_on_every_state_change(wiring, clock, tmp_path):
    scheduler, queue, order_repo, sample_repo, job = wiring
    repo = ProductionQueueRepository(path=tmp_path / "production_queue.json")
    scheduler._queue_repository = repo

    scheduler.check_and_complete()  # records start, auto-syncs
    _, cursor_after_start, _ = repo.load_snapshot()
    assert cursor_after_start == clock()

    clock.advance(minutes=10)  # partial credit
    scheduler.check_and_complete()
    jobs, _, credited_units = repo.load_snapshot()
    assert len(jobs) == 1
    assert credited_units == 5  # floor(10/40*20)

    clock.advance(minutes=30)  # total 40 -> completes
    scheduler.check_and_complete()
    jobs, cursor, credited_units = repo.load_snapshot()
    assert jobs == []
    assert cursor is None
    assert credited_units == 0


def test_restore_state_sets_cursor_and_credited_units_without_resetting_elapsed_time(wiring, clock):
    scheduler, queue, order_repo, sample_repo, job = wiring
    started_at = clock()
    scheduler.restore_state(cursor=started_at, credited_units=5)

    clock.advance(minutes=10)  # 10 more minutes on top of the restored baseline
    scheduler.check_and_complete()

    # credited should reflect elapsed=10 from the RESTORED cursor, not from
    # a freshly-reset one: floor(10/40*20)=5, same as what was restored, so
    # no additional delta should be applied at exactly this elapsed time
    # (this also proves restore_state did not just reset to "now").
    assert sample_repo.get("S-001").stock == 0  # delta=5-5=0, nothing new credited yet
    clock.advance(minutes=5)  # elapsed=15 from the restored baseline
    scheduler.check_and_complete()
    assert sample_repo.get("S-001").stock == 2  # floor(15/40*20)=7, delta=7-5=2


def test_restore_state_with_none_cursor_behaves_like_never_polled(wiring, clock):
    scheduler, queue, order_repo, sample_repo, job = wiring
    scheduler.restore_state(cursor=None, credited_units=0)

    completed = scheduler.check_and_complete()

    assert completed == []
    assert len(queue) == 1  # merely records the start, doesn't complete


def test_full_restart_cycle_resumes_job_using_persisted_cursor(clock, tmp_path):
    """Simulates a process restart: scheduler A enqueues+starts a job and
    syncs it to disk; scheduler B (a fresh instance, as a new process
    would construct) loads the snapshot, re-enqueues the same job into a
    NEW ProductionQueue, restores the cursor/credited_units, and must
    still complete the job at the correct elapsed time (not restart the
    clock from scratch).
    """
    sample_repo = InMemorySampleRepository()
    order_repo = InMemoryOrderRepository()
    queue_a = ProductionQueue()
    repo_path = tmp_path / "production_queue.json"
    queue_repo = ProductionQueueRepository(path=repo_path)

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
    queue_a.enqueue(job)  # total_time = 10 minutes

    scheduler_a = ProductionScheduler(queue_a, order_repo, sample_repo, clock=clock, queue_repository=queue_repo)
    scheduler_a.check_and_complete()  # records start (t=0), auto-syncs

    clock.advance(minutes=6)  # "process restart" happens here, 6 of 10 minutes already elapsed

    # --- simulate a fresh process: new queue, new scheduler, load from disk ---
    queue_b = ProductionQueue()
    loaded_jobs, loaded_cursor, loaded_credited_units = queue_repo.load_snapshot()
    for loaded_job in loaded_jobs:
        queue_b.enqueue(loaded_job)
    scheduler_b = ProductionScheduler(queue_b, order_repo, sample_repo, clock=clock, queue_repository=queue_repo)
    scheduler_b.restore_state(cursor=loaded_cursor, credited_units=loaded_credited_units)

    completed = scheduler_b.check_and_complete()
    assert completed == []  # only 6 of 10 minutes elapsed, not done yet

    clock.advance(minutes=4)  # total elapsed = 10 = total_time
    completed = scheduler_b.check_and_complete()

    assert len(completed) == 1
    assert completed[0]["orderId"] == "ORD-20260715-0001"
    assert order_repo.get("ORD-20260715-0001").status == OrderStatus.CONFIRMED
    assert len(queue_b) == 0
