"""Persists ProductionScheduler's queue + timing state — scaffold.

Decision (docs/DECISIONS.md, "생산 큐/스케줄러 상태의 영속화 부재"): the
production queue (jobs) and the scheduler's timing state (cursor,
credited units) exist only in memory today, so a PRODUCING order can
never complete once the process restarts (the queue is rebuilt empty).
This repository persists a snapshot of that state to its own JSON file
(`integration/paths.PRODUCTION_QUEUE_PATH`), analogous to how
`data-persistence`'s SampleRepository/OrderRepository persist Sample/
Order — but this lives in the integration layer, not data-persistence,
because queue/timing state is integration-owned (console-mvc's
ProductionJob/ProductionQueue intentionally carry no wall-clock state).

Not yet implemented — signatures only, filled in during the [ACTION]
step.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from model.production import ProductionJob


class ProductionQueueRepository:
    DEFAULT_PATH: Path

    def __init__(self, path: Path | str | None = None) -> None:
        raise NotImplementedError

    def save_snapshot(
        self,
        jobs: list[ProductionJob],
        cursor: datetime | None,
        credited_units: int,
    ) -> None:
        """Will persist the given FIFO job list plus cursor/credited_units."""
        raise NotImplementedError

    def load_snapshot(self) -> tuple[list[ProductionJob], datetime | None, int]:
        """Will return (jobs, cursor, credited_units), or ([], None, 0) if
        no snapshot file exists yet.
        """
        raise NotImplementedError
