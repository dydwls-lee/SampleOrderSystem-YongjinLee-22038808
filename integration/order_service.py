"""Order creation service — integration-layer owner of the
`Order.sampleId` referential-integrity rule.

Decision (docs/DECISIONS.md, "Order.sampleId 참조 무결성 검증 주체 미지정" and
"참조무결성 검증 코드의 위치"): the actual existence check for
`sampleId` is a cross-module concern, so it belongs to the integration
layer rather than to `data-persistence` or `console-mvc`. The chosen
implementation shape is a standalone service class in this layer (option
A) — not a wrapper around `console-mvc`'s `OrderController` (option B
was rejected).

Note that `OrderController.place_order` already independently checks
`sample_repository.get(sample_id) is None` and raises `ValueError`, so as
long as the injected SampleRepository adapter correctly returns `None`
for unknown ids, referential integrity is already enforced through
dependency injection alone. This service is intentionally redundant with
that check (defense in depth per the decision) — it gives the
integration layer one explicit, testable place that owns the rule,
before ever calling into the controller. Do not remove the controller's
own check to "simplify" this.
"""

from __future__ import annotations

from controller.order_controller import OrderController
from model.repository import SampleRepository


class UnknownSampleError(ValueError):
    """Raised when an order is requested for a sampleId with no matching Sample."""


class OrderCreationService:
    def __init__(self, order_controller: OrderController, sample_repository: SampleRepository) -> None:
        self._order_controller = order_controller
        self._samples = sample_repository

    def create_order(self, sample_id: str, customer_name: str, quantity: int) -> dict:
        if self._samples.get(sample_id) is None:
            raise UnknownSampleError(f"unknown sample id: {sample_id}")
        return self._order_controller.place_order(sample_id, customer_name, quantity)
