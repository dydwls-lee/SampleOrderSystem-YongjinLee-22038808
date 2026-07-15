"""Tests for integration.order_service — the order creation service.

Decision (docs/DECISIONS.md, "참조무결성 검증 코드의 위치", option A): a
separate "order creation service" class lives in the integration layer
and explicitly checks sample existence before delegating to console-mvc's
`OrderController.place_order`. This is intentionally redundant with
`OrderController.place_order`'s own `sample_repository.get(...) is None`
check (defense in depth) — the point of this service is to give the
integration layer a single, explicit, testable owner of the rule, not to
remove the controller's own check.
"""

from __future__ import annotations

import pytest

from integration import bootstrap

bootstrap.ensure_module_paths()

from controller.order_controller import OrderController
from model.order import OrderStatus
from model.repository import InMemoryOrderRepository, InMemorySampleRepository
from model.sample import Sample

from integration.order_service import OrderCreationService, UnknownSampleError


@pytest.fixture
def wiring():
    sample_repo = InMemorySampleRepository()
    order_repo = InMemoryOrderRepository()
    sample_repo.add(Sample(id="S-001", name="웨이퍼", avg_production_time=1.0, yield_rate=0.9, stock=10))
    order_controller = OrderController(order_repo, sample_repo)
    service = OrderCreationService(order_controller, sample_repo)
    return service, order_repo


def test_create_order_for_unknown_sample_raises_before_reaching_controller(wiring):
    service, order_repo = wiring

    with pytest.raises(UnknownSampleError):
        service.create_order("S-999", "고객사", 5)

    # never reached the controller/repository: no order was persisted
    assert order_repo.list() == []


def test_create_order_for_known_sample_succeeds(wiring):
    service, order_repo = wiring

    result = service.create_order("S-001", "고객사", 5)

    assert result["status"] == OrderStatus.RESERVED.value
    assert result["sampleId"] == "S-001"
    persisted = order_repo.list()
    assert len(persisted) == 1
    assert persisted[0].status == OrderStatus.RESERVED
