"""Repository adapters bridging console-mvc's abstract repository
interfaces onto data-persistence's JSON-backed repository implementations.

Decision (docs/DECISIONS.md, "4개 서브모듈을 하나의 실행 앱으로 묶는 방식"):
the two submodules expose differently-shaped Repository contracts —
console-mvc's `model.repository.SampleRepository`/`OrderRepository` are
abstract interfaces with `add`/`get`/`list`/`update`(+`find_by_name` /
`list_by_status`), while data-persistence's concrete
`SampleRepository`/`OrderRepository` expose `save`/`find_all`/`find_by_id`/
`find_by_name_containing` or `find_by_status`/`update_stock`/
`update_status`. Bridging happens here, in the integration layer, without
modifying either submodule.

Model bridging: console-mvc's `model.sample.Sample`/`model.order.Order`
and data-persistence's `data_persistence.models.Sample`/`Order` are
different classes with identical wire-format dict keys (per
docs/SCHEMA.md), so round-tripping through `to_dict()`/`from_dict()` is
the correct bridge (rather than trying to share dataclass instances).

Status representation: console-mvc's `Order.status` is an `OrderStatus`
enum; data-persistence's `Order.status` is the plain string equal to the
enum's `.value`. Because `MvcOrder.to_dict()` already emits
`status.value` (a plain string) and `DpOrder.from_dict()` only ever reads
plain strings, and vice versa, round-tripping through dicts handles this
conversion for free — no separate mapping code is needed.
"""

from __future__ import annotations

from typing import Optional

from integration import bootstrap

bootstrap.ensure_module_paths()

from data_persistence.models import Order as DpOrder  # noqa: E402
from data_persistence.models import Sample as DpSample  # noqa: E402
from data_persistence.order_repository import OrderRepository as DpOrderRepository  # noqa: E402
from data_persistence.sample_repository import SampleRepository as DpSampleRepository  # noqa: E402
from model.order import Order as MvcOrder  # noqa: E402
from model.order import OrderStatus  # noqa: E402
from model.repository import OrderRepository as MvcOrderRepository  # noqa: E402
from model.repository import SampleRepository as MvcSampleRepository  # noqa: E402
from model.sample import Sample as MvcSample  # noqa: E402


class SampleRepositoryAdapter(MvcSampleRepository):
    """console-mvc SampleRepository interface, backed by data-persistence."""

    def __init__(self, dp_repository: DpSampleRepository) -> None:
        self._dp = dp_repository

    def add(self, sample: MvcSample) -> None:
        if self._dp.find_by_id(sample.id) is not None:
            raise ValueError(f"sample id already exists: {sample.id}")
        self._dp.save(DpSample.from_dict(sample.to_dict()))

    def get(self, sample_id: str) -> Optional[MvcSample]:
        dp_sample = self._dp.find_by_id(sample_id)
        return MvcSample.from_dict(dp_sample.to_dict()) if dp_sample is not None else None

    def list(self) -> list[MvcSample]:
        return [MvcSample.from_dict(s.to_dict()) for s in self._dp.find_all()]

    def update(self, sample: MvcSample) -> None:
        if self._dp.find_by_id(sample.id) is None:
            raise ValueError(f"sample id not found: {sample.id}")
        self._dp.save(DpSample.from_dict(sample.to_dict()))

    def find_by_name(self, keyword: str) -> list[MvcSample]:
        return [MvcSample.from_dict(s.to_dict()) for s in self._dp.find_by_name_containing(keyword)]


class OrderRepositoryAdapter(MvcOrderRepository):
    """console-mvc OrderRepository interface, backed by data-persistence."""

    def __init__(self, dp_repository: DpOrderRepository) -> None:
        self._dp = dp_repository

    def add(self, order: MvcOrder) -> None:
        if self._dp.find_by_id(order.order_id) is not None:
            raise ValueError(f"order id already exists: {order.order_id}")
        self._dp.save(DpOrder.from_dict(order.to_dict()))

    def get(self, order_id: str) -> Optional[MvcOrder]:
        dp_order = self._dp.find_by_id(order_id)
        return MvcOrder.from_dict(dp_order.to_dict()) if dp_order is not None else None

    def list(self) -> list[MvcOrder]:
        return [MvcOrder.from_dict(o.to_dict()) for o in self._dp.find_all()]

    def update(self, order: MvcOrder) -> None:
        if self._dp.find_by_id(order.order_id) is None:
            raise ValueError(f"order id not found: {order.order_id}")
        self._dp.save(DpOrder.from_dict(order.to_dict()))

    def list_by_status(self, status: OrderStatus) -> list[MvcOrder]:
        return [MvcOrder.from_dict(o.to_dict()) for o in self._dp.find_by_status(status.value)]
