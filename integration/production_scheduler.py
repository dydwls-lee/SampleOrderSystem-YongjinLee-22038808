"""Automatic PRODUCING -> CONFIRMED transition scheduler.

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
given job is observed as `queue.current()`, keyed by `order_id` (unique
per job). `check_and_complete()` is meant to be called from the
integration layer's own wiring at interaction points (see
`integration.app_wiring` for where it is actually hooked in) — never from
inside console-mvc's own loop.
"""

from __future__ import annotations

from datetime import datetime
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
    ) -> None:
        self._queue = production_queue
        self._orders = order_repository
        self._samples = sample_repository
        self._clock = clock
        self._started_at_by_order_id: dict[str, datetime] = {}

    def check_and_complete(self) -> list[dict]:
        """Complete every current job whose production time has elapsed.

        Loops so that, if nobody polled for a while, multiple jobs that
        finished in the meantime are all completed in one call. Returns
        the list of completed orders (as dicts, in completion order).
        """
        completed: list[dict] = []
        while True:
            job = self._queue.current()
            if job is None:
                break

            started_at = self._started_at_by_order_id.get(job.order_id)
            if started_at is None:
                # First time we've observed this job as current: this is
                # our only signal for "production started now".
                self._started_at_by_order_id[job.order_id] = self._clock()
                break

            elapsed_minutes = (self._clock() - started_at).total_seconds() / 60
            if elapsed_minutes < job.total_time:
                break

            completed.append(self._complete_job(job))
        return completed

    def _complete_job(self, job: ProductionJob) -> dict:
        order = self._orders.get(job.order_id)
        if order is None:
            raise ValueError(f"unknown order id: {job.order_id}")
        sample = self._samples.get(job.sample_id)
        if sample is None:
            raise ValueError(f"unknown sample id: {job.sample_id}")

        # Net effect: surplus production (actual_quantity over-produces
        # relative to the shortage) stays behind as stock.
        sample.stock += job.actual_quantity
        sample.stock -= order.quantity
        self._samples.update(sample)

        order.transition_to(OrderStatus.CONFIRMED)
        self._orders.update(order)

        self._queue.complete_current()
        self._started_at_by_order_id.pop(job.order_id, None)
        return order.to_dict()
