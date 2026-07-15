"""Automatic PRODUCING -> CONFIRMED transition scheduler, with
time-proportional partial output credited while a job is still in
progress.

Decision (docs/DECISIONS.md, "생산 완료(PRODUCING -> CONFIRMED) 전이의 담당
모듈 미정" and "생산완료(PRODUCING -> CONFIRMED) 트리거 방식", option B): the
transition is owned by the integration layer, not by any submodule, and
is triggered automatically — but "automatic" necessarily means "polled
whenever the app is interacted with", because none of the submodules run
a background thread/process. console-mvc's `model.production.ProductionJob`
has a `total_time` (minutes) but no wall-clock timestamp of when it
started, and `ProductionQueue` only exposes `current()` (a peek) with no
"job started" hook. This scheduler works around that without touching
console-mvc's code: it records, itself, the first wall-clock moment a
given job is observed as `queue.current()`. `check_and_complete()` is
meant to be called from the integration layer's own wiring at
interaction points (see `integration.app_wiring` for where it is
actually hooked in) — never from inside console-mvc's own loop.

Decision (docs/DECISIONS.md, "생산 진행 중 시간 비례 부분 산출량 반영"): a
single production line produces samples one at a time
(`avg_production_time` is per-unit), so while a job is still in
progress, the units already produced should already be usable stock —
not withheld until the whole job finishes. Partial credit formula:
given `elapsed_minutes` since the job became current, the cumulative
completed-unit count is
`floor(elapsed_minutes / job.total_time * job.actual_quantity)`
(clamped to `[0, actual_quantity]`; note `total_time == avg_time *
actual_quantity` exactly, so this is equivalent to
`floor(elapsed_minutes / avg_time)` without needing `avg_time`
separately). Only the delta versus what was already credited is added
to stock on each poll, so repeated polls never double-count. At final
completion, only the remaining (not-yet-credited) units are added,
then the order's quantity is deducted as before — the total net effect
across the job's lifetime is unchanged: `+actual_quantity
-order.quantity`.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Callable

from model.order import OrderStatus
from model.production import ProductionJob, ProductionQueue
from model.repository import OrderRepository, SampleRepository


class ProductionScheduler:
    def __init__(
        self,
        production_queue: ProductionQueue,
        order_repository: OrderRepository,
        sample_repository: SampleRepository,
        clock: Callable[[], datetime] = datetime.now,
        queue_repository: "ProductionQueueRepository | None" = None,
    ) -> None:
        self._queue = production_queue
        self._orders = order_repository
        self._samples = sample_repository
        self._clock = clock
        # Scaffold (docs/DECISIONS.md, "생산 큐/스케줄러 상태의 영속화 부재"):
        # when set, this scheduler persists its own queue+timing snapshot
        # via `sync()` -- called internally at the end of
        # check_and_complete(), and externally by the approval facade
        # right after a new job is enqueued (see integration/app_wiring.py).
        self._queue_repository = queue_repository
        # Single rolling cursor, not one timestamp per job: the production
        # line is a single FIFO lane, so at most one job is "current" at a
        # time. The cursor represents "the notional wall-clock moment the
        # current job's production slot began." On completion the cursor
        # advances by exactly `job.total_time` (not reset to "now"), so any
        # leftover elapsed time immediately carries over to the next job in
        # the same check_and_complete() call — this is what lets a single
        # poll after a long idle period catch up and complete several
        # backlogged jobs in one go, matching how a real single production
        # line would have processed them back-to-back without gaps.
        self._cursor: datetime | None = None
        # Units already credited to stock for the CURRENT job (resets to 0
        # whenever the cursor is (re)established for a new job).
        self._credited_units = 0

    def restore_state(self, cursor: datetime | None, credited_units: int) -> None:
        """Sets the scheduler's internal cursor/credited_units directly,
        bypassing the normal "first observation" logic — used right after
        `app_wiring` has re-enqueued jobs loaded from a persisted snapshot
        at startup, so elapsed-time tracking continues from where it left
        off rather than restarting the clock.
        """
        self._cursor = cursor
        self._credited_units = credited_units

    def sync(self) -> None:
        """Serializes the current queue (current + pending jobs) plus
        cursor/credited_units and saves it via `self._queue_repository`
        (a no-op if none was provided). Called internally by
        check_and_complete() whenever state changes, and externally by
        the approval facade right after a new job is enqueued.
        """
        if self._queue_repository is None:
            return

        current = self._queue.current()
        jobs = [current, *self._queue.pending()] if current is not None else []
        self._queue_repository.save_snapshot(jobs, self._cursor, self._credited_units)

    def check_and_complete(self) -> list[dict]:
        """Complete every current job whose production time has elapsed,
        crediting partial output proportionally for the job still in
        progress (if any) along the way.

        Loops so that, if nobody polled for a while, multiple jobs that
        finished in the meantime are all completed in one call. Returns
        the list of completed orders (as dicts, in completion order).
        """
        completed: list[dict] = []
        while True:
            job = self._queue.current()
            if job is None:
                self._cursor = None
                self._credited_units = 0
                break

            if self._cursor is None:
                # First time we've observed this job as current: this is
                # our only signal for "production started now".
                self._cursor = self._clock()
                self._credited_units = 0
                break

            elapsed_minutes = (self._clock() - self._cursor).total_seconds() / 60
            if elapsed_minutes < job.total_time:
                self._credit_partial_progress(job, elapsed_minutes)
                break

            self._cursor += timedelta(minutes=job.total_time)
            completed.append(self._complete_job(job))
            self._credited_units = 0

        self.sync()
        return completed

    def now(self) -> datetime:
        """Exposes the injected clock's current time, so callers (e.g.
        `integration.production_dashboard`) can compute a live
        "remaining time" without duplicating the FIFO-accumulation logic
        in `estimated_completion_times()`.
        """
        return self._clock()

    def estimated_completion_times(self) -> dict[str, datetime]:
        """Estimated wall-clock completion time for every job currently in
        the queue (current + pending), assuming FIFO back-to-back
        processing with no further gaps. Read-only — does not mutate the
        cursor or any stock/order state.

        If the current job has never been polled yet (no cursor), the
        estimate assumes it starts right now (its full `total_time`
        remains). Otherwise the remaining time is `total_time - elapsed`
        based on the existing cursor. Each pending job's estimate is the
        previous job's completion time plus its own `total_time`.
        """
        current = self._queue.current()
        if current is None:
            return {}

        if self._cursor is None:
            remaining = current.total_time
        else:
            elapsed_minutes = (self._clock() - self._cursor).total_seconds() / 60
            remaining = max(current.total_time - elapsed_minutes, 0)

        completion = self._clock() + timedelta(minutes=remaining)
        times = {current.order_id: completion}

        for job in self._queue.pending():
            completion = completion + timedelta(minutes=job.total_time)
            times[job.order_id] = completion

        return times

    def _credit_partial_progress(self, job: ProductionJob, elapsed_minutes: float) -> None:
        progressed_units = int(elapsed_minutes / job.total_time * job.actual_quantity)
        progressed_units = max(0, min(progressed_units, job.actual_quantity))
        delta = progressed_units - self._credited_units
        if delta <= 0:
            return

        sample = self._samples.get(job.sample_id)
        if sample is None:
            raise ValueError(f"unknown sample id: {job.sample_id}")
        sample.stock += delta
        self._samples.update(sample)
        self._credited_units = progressed_units

    def _complete_job(self, job: ProductionJob) -> dict:
        order = self._orders.get(job.order_id)
        if order is None:
            raise ValueError(f"unknown order id: {job.order_id}")
        sample = self._samples.get(job.sample_id)
        if sample is None:
            raise ValueError(f"unknown sample id: {job.sample_id}")

        # Only the units not already credited via partial progress are
        # added here, so the total added across the job's lifetime is
        # exactly actual_quantity regardless of how many partial polls
        # happened in between.
        remaining_units = job.actual_quantity - self._credited_units
        sample.stock += remaining_units
        sample.stock -= order.quantity
        self._samples.update(sample)

        order.transition_to(OrderStatus.CONFIRMED)
        self._orders.update(order)

        self._queue.complete_current()
        return order.to_dict()
