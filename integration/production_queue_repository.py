"""Persists ProductionScheduler's queue + timing state.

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

Snapshot shape (not part of docs/SCHEMA.md's shared contract — this is
purely internal integration-layer state, not a submodule interchange
format):
    {"jobs": [{"orderId", "sampleId", "actualQuantity", "totalTime"}, ...],
     "cursor": ISO-8601 string or null,
     "creditedUnits": int}
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from model.production import ProductionJob

from integration.paths import PRODUCTION_QUEUE_PATH


class ProductionQueueRepository:
    DEFAULT_PATH = PRODUCTION_QUEUE_PATH

    def __init__(self, path: Path | str | None = None) -> None:
        self._path = Path(path) if path is not None else self.DEFAULT_PATH

    def save_snapshot(
        self,
        jobs: list[ProductionJob],
        cursor: datetime | None,
        credited_units: int,
    ) -> None:
        data = {
            "jobs": [
                {
                    "orderId": job.order_id,
                    "sampleId": job.sample_id,
                    "actualQuantity": job.actual_quantity,
                    "totalTime": job.total_time,
                }
                for job in jobs
            ],
            "cursor": cursor.isoformat() if cursor is not None else None,
            "creditedUnits": credited_units,
        }
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def load_snapshot(self) -> tuple[list[ProductionJob], datetime | None, int]:
        if not self._path.exists():
            return [], None, 0

        data = json.loads(self._path.read_text(encoding="utf-8"))
        jobs = [
            ProductionJob(
                order_id=item["orderId"],
                sample_id=item["sampleId"],
                actual_quantity=item["actualQuantity"],
                total_time=item["totalTime"],
            )
            for item in data.get("jobs", [])
        ]
        cursor_str = data.get("cursor")
        cursor = datetime.fromisoformat(cursor_str) if cursor_str is not None else None
        credited_units = data.get("creditedUnits", 0)
        return jobs, cursor, credited_units
