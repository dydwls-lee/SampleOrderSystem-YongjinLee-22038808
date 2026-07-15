"""Tests for integration.production_queue_repository.ProductionQueueRepository —
JSON persistence of ProductionScheduler's queue+timing snapshot.
"""

from __future__ import annotations

from datetime import datetime

from integration import bootstrap

bootstrap.ensure_module_paths()

from model.production import ProductionJob

from integration.production_queue_repository import ProductionQueueRepository


def _job(order_id: str) -> ProductionJob:
    return ProductionJob(order_id=order_id, sample_id="S-001", actual_quantity=20, total_time=40.0)


def test_missing_file_loads_as_empty_snapshot(tmp_path):
    repo = ProductionQueueRepository(path=tmp_path / "production_queue.json")

    jobs, cursor, credited_units = repo.load_snapshot()

    assert jobs == []
    assert cursor is None
    assert credited_units == 0


def test_save_then_load_round_trips_jobs_cursor_and_credited_units(tmp_path):
    path = tmp_path / "production_queue.json"
    repo = ProductionQueueRepository(path=path)
    jobs = [_job("ORD-1"), _job("ORD-2")]
    cursor = datetime(2026, 7, 15, 9, 30, 0)

    repo.save_snapshot(jobs, cursor, credited_units=7)
    loaded_jobs, loaded_cursor, loaded_credited_units = repo.load_snapshot()

    assert [j.order_id for j in loaded_jobs] == ["ORD-1", "ORD-2"]
    assert loaded_jobs[0].sample_id == "S-001"
    assert loaded_jobs[0].actual_quantity == 20
    assert loaded_jobs[0].total_time == 40.0
    assert loaded_cursor == cursor
    assert loaded_credited_units == 7


def test_save_snapshot_with_none_cursor_round_trips_as_none(tmp_path):
    path = tmp_path / "production_queue.json"
    repo = ProductionQueueRepository(path=path)

    repo.save_snapshot([_job("ORD-1")], cursor=None, credited_units=0)
    _, loaded_cursor, loaded_credited_units = repo.load_snapshot()

    assert loaded_cursor is None
    assert loaded_credited_units == 0


def test_save_snapshot_overwrites_previous_snapshot(tmp_path):
    path = tmp_path / "production_queue.json"
    repo = ProductionQueueRepository(path=path)

    repo.save_snapshot([_job("ORD-1"), _job("ORD-2")], cursor=None, credited_units=0)
    repo.save_snapshot([_job("ORD-3")], cursor=None, credited_units=0)

    jobs, _, _ = repo.load_snapshot()
    assert [j.order_id for j in jobs] == ["ORD-3"]


def test_save_snapshot_creates_parent_directory_if_missing(tmp_path):
    path = tmp_path / "nested" / "dir" / "production_queue.json"
    repo = ProductionQueueRepository(path=path)

    repo.save_snapshot([], cursor=None, credited_units=0)

    assert path.exists()


def test_default_path_is_pinned_production_queue_path():
    from integration.paths import PRODUCTION_QUEUE_PATH

    repo = ProductionQueueRepository()

    assert repo._path == PRODUCTION_QUEUE_PATH
