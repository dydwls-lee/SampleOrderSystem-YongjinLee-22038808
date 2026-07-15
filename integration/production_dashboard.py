"""Enriched 생산라인 조회 display — scaffold.

Decision (docs/DECISIONS.md, "생산라인 조회 화면 상세화"): combines
console-mvc's `ProductionQueue`/`Order`/`Sample` data with the
integration layer's `ProductionScheduler` timing (order quantity,
current stock, shortage-versus-current-stock, actual production
quantity, total production time, and a FIFO-projected estimated
completion time per job). This lives here rather than in console-mvc
because estimated completion time depends on `ProductionScheduler`'s
elapsed-time cursor, which is integration-layer-only by design.

Not yet implemented — signatures only, filled in during the [ACTION]
step.
"""

from __future__ import annotations

from model.production import ProductionQueue
from model.repository import OrderRepository, SampleRepository

from integration.production_scheduler import ProductionScheduler


def build_rows(
    queue: ProductionQueue,
    order_repo: OrderRepository,
    sample_repo: SampleRepository,
    scheduler: ProductionScheduler,
) -> list[dict]:
    """Will return one row per job (current + pending, FIFO order) with
    orderId/sampleId/orderQuantity/stock/shortage/actualQuantity/
    totalTime/estimatedCompletion.
    """
    raise NotImplementedError


def render_rows(rows: list[dict]) -> str:
    """Will render `build_rows()`'s output as a console table."""
    raise NotImplementedError
