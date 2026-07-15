"""Tests for integration.adapters — Repository adapters bridging
console-mvc's abstract model.repository.{Sample,Order}Repository
interfaces onto data-persistence's JSON-backed repository
implementations.

Uses a temp directory for the underlying JSON files (both
data-persistence repositories accept a `path` constructor arg for
exactly this purpose), so tests never touch the real pinned data files.
"""

from __future__ import annotations

import pytest

from integration import bootstrap

bootstrap.ensure_module_paths()

from data_persistence.order_repository import OrderRepository as DpOrderRepository
from data_persistence.sample_repository import SampleRepository as DpSampleRepository
from model.order import Order, OrderStatus
from model.repository import OrderRepository as MvcOrderRepositoryInterface
from model.repository import SampleRepository as MvcSampleRepositoryInterface
from model.sample import Sample

from integration.adapters import OrderRepositoryAdapter, SampleRepositoryAdapter


@pytest.fixture
def sample_repo(tmp_path):
    dp_repo = DpSampleRepository(path=tmp_path / "samples.json")
    return SampleRepositoryAdapter(dp_repo)


@pytest.fixture
def order_repo(tmp_path):
    dp_repo = DpOrderRepository(path=tmp_path / "orders.json")
    return OrderRepositoryAdapter(dp_repo)


def make_sample(sample_id="S-001", stock=10):
    return Sample(id=sample_id, name="웨이퍼", avg_production_time=1.0, yield_rate=0.9, stock=stock)


def make_order(order_id="ORD-20260715-0001", sample_id="S-001", status=OrderStatus.RESERVED):
    order = Order(
        order_id=order_id,
        sample_id=sample_id,
        customer_name="고객사",
        quantity=5,
        created_at="2026-07-15T00:00:00",
    )
    if status is not OrderStatus.RESERVED:
        order.transition_to(status)
    return order


# -- interface conformance ------------------------------------------------


def test_sample_repository_adapter_implements_mvc_interface(sample_repo):
    assert isinstance(sample_repo, MvcSampleRepositoryInterface)


def test_order_repository_adapter_implements_mvc_interface(order_repo):
    assert isinstance(order_repo, MvcOrderRepositoryInterface)


# -- Sample adapter ---------------------------------------------------------


def test_sample_add_then_get_round_trips(sample_repo):
    sample_repo.add(make_sample())

    fetched = sample_repo.get("S-001")

    assert fetched is not None
    assert isinstance(fetched, Sample)
    assert fetched.id == "S-001"
    assert fetched.stock == 10


def test_sample_get_returns_none_for_unknown_id(sample_repo):
    assert sample_repo.get("S-999") is None


def test_sample_add_raises_if_id_already_exists(sample_repo):
    sample_repo.add(make_sample())

    with pytest.raises(ValueError):
        sample_repo.add(make_sample())


def test_sample_update_raises_if_id_does_not_exist(sample_repo):
    with pytest.raises(ValueError):
        sample_repo.update(make_sample())


def test_sample_update_persists_changes(sample_repo):
    sample_repo.add(make_sample(stock=10))

    updated = make_sample(stock=3)
    sample_repo.update(updated)

    assert sample_repo.get("S-001").stock == 3


def test_sample_list_returns_all(sample_repo):
    sample_repo.add(make_sample("S-001"))
    sample_repo.add(make_sample("S-002"))

    ids = {s.id for s in sample_repo.list()}

    assert ids == {"S-001", "S-002"}


def test_sample_find_by_name(sample_repo):
    sample_repo.add(Sample(id="S-001", name="실리콘 웨이퍼", avg_production_time=1.0, yield_rate=0.9, stock=1))
    sample_repo.add(Sample(id="S-002", name="사파이어 기판", avg_production_time=1.0, yield_rate=0.9, stock=1))

    results = sample_repo.find_by_name("웨이퍼")

    assert [s.id for s in results] == ["S-001"]


def test_sample_persists_across_adapter_instances(tmp_path):
    path = tmp_path / "samples.json"
    SampleRepositoryAdapter(DpSampleRepository(path=path)).add(make_sample())

    reloaded = SampleRepositoryAdapter(DpSampleRepository(path=path))
    assert reloaded.get("S-001") is not None


# -- Order adapter -----------------------------------------------------------


def test_order_add_then_get_round_trips(order_repo):
    order_repo.add(make_order())

    fetched = order_repo.get("ORD-20260715-0001")

    assert fetched is not None
    assert isinstance(fetched, Order)
    assert fetched.status == OrderStatus.RESERVED


def test_order_get_returns_none_for_unknown_id(order_repo):
    assert order_repo.get("ORD-does-not-exist") is None


def test_order_add_raises_if_id_already_exists(order_repo):
    order_repo.add(make_order())

    with pytest.raises(ValueError):
        order_repo.add(make_order())


def test_order_update_raises_if_id_does_not_exist(order_repo):
    with pytest.raises(ValueError):
        order_repo.update(make_order())


def test_order_update_persists_status_transition(order_repo):
    order_repo.add(make_order())

    order = order_repo.get("ORD-20260715-0001")
    order.transition_to(OrderStatus.CONFIRMED)
    order_repo.update(order)

    assert order_repo.get("ORD-20260715-0001").status == OrderStatus.CONFIRMED


def test_order_list_by_status_filters_and_converts_enum(order_repo):
    order_repo.add(make_order("ORD-20260715-0001", status=OrderStatus.RESERVED))
    order_repo.add(make_order("ORD-20260715-0002", status=OrderStatus.CONFIRMED))

    reserved = order_repo.list_by_status(OrderStatus.RESERVED)

    assert [o.order_id for o in reserved] == ["ORD-20260715-0001"]
    assert all(o.status == OrderStatus.RESERVED for o in reserved)


def test_order_list_returns_all(order_repo):
    order_repo.add(make_order("ORD-20260715-0001"))
    order_repo.add(make_order("ORD-20260715-0002"))

    ids = {o.order_id for o in order_repo.list()}

    assert ids == {"ORD-20260715-0001", "ORD-20260715-0002"}
