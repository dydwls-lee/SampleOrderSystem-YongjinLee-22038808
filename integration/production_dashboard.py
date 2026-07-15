"""Enriched 생산라인 조회 display.

Decision (docs/DECISIONS.md, "생산라인 조회 화면 상세화"): combines
console-mvc's `ProductionQueue`/`Order`/`Sample` data with the
integration layer's `ProductionScheduler` timing (order quantity,
current stock, shortage-versus-current-stock, actual production
quantity, remaining time, and a FIFO-projected estimated completion
time per job). This lives here rather than in console-mvc because
estimated completion time depends on `ProductionScheduler`'s
elapsed-time cursor, which is integration-layer-only by design.

"부족분" here is a LIVE value (`max(order.quantity - current stock, 0)`),
not the historical shortage that originally sized the job — showing the
current shortfall is more useful for an operator glancing at the queue,
and avoids needing to store historical shortage on console-mvc's
`ProductionJob` (which would require modifying that submodule).

Decision (docs/DECISIONS.md, "생산라인 조회 화면의 '총생산시간' →
'남은시간'으로 교체"): `job.total_time` is a fixed per-job constant that
never changes across polls (looks like nothing is happening to a human
watching the queue). Replaced with `remainingMinutes`
(`estimatedCompletion - scheduler.now()`), which genuinely decreases
each time it's polled. `estimatedCompletion` itself correctly stays a
fixed target timestamp and is kept as-is.
"""

from __future__ import annotations

from datetime import datetime

from model.production import ProductionQueue
from model.repository import OrderRepository, SampleRepository

from integration.production_scheduler import ProductionScheduler


def build_rows(
    queue: ProductionQueue,
    order_repo: OrderRepository,
    sample_repo: SampleRepository,
    scheduler: ProductionScheduler,
) -> list[dict]:
    current = queue.current()
    if current is None:
        return []

    jobs = [current, *queue.pending()]
    completion_times = scheduler.estimated_completion_times()
    now = scheduler.now()

    rows = []
    for job in jobs:
        order = order_repo.get(job.order_id)
        sample = sample_repo.get(job.sample_id)
        order_quantity = order.quantity if order is not None else None
        stock = sample.stock if sample is not None else None
        shortage = max(order_quantity - stock, 0) if order_quantity is not None and stock is not None else None
        completion = completion_times.get(job.order_id)
        remaining_minutes = (completion - now).total_seconds() / 60 if completion is not None else None
        rows.append(
            {
                "orderId": job.order_id,
                "sampleId": job.sample_id,
                "orderQuantity": order_quantity,
                "stock": stock,
                "shortage": shortage,
                "actualQuantity": job.actual_quantity,
                "remainingMinutes": remaining_minutes,
                "estimatedCompletion": completion,
            }
        )
    return rows


def render_rows(rows: list[dict]) -> str:
    if not rows:
        return "생산 큐가 비어 있습니다."

    lines = [
        "=== 생산 라인 현황 (상세) ===",
        "주문번호               시료ID  주문량  재고    부족분  실생산량  남은시간(분)  예상완료시각",
    ]
    for i, row in enumerate(rows):
        marker = "[생산중]" if i == 0 else f"[대기{i}]"
        completion = row["estimatedCompletion"]
        completion_str = completion.strftime("%Y-%m-%d %H:%M") if isinstance(completion, datetime) else "-"
        remaining = row["remainingMinutes"]
        remaining_str = f"{remaining:.1f}" if remaining is not None else "-"
        lines.append(
            f"{marker} {row['orderId']:<20} {row['sampleId']:<7} {row['orderQuantity']:<7} "
            f"{row['stock']:<7} {row['shortage']:<7} {row['actualQuantity']:<9} "
            f"{remaining_str:<13} {completion_str}"
        )
    return "\n".join(lines)
