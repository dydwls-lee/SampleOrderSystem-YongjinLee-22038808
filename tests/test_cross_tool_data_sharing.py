"""Permanent regression for docs/STEPS.md Step 2-7: the main app,
dummy-data-generator, and data-monitor must all interpret the shared
data directory identically, including the REJECTED status that only
data-monitor (not the main console's monitoring menu) surfaces.

This formalizes what Step 2-7's scenario-tester verified ad hoc in a
scratch script, as a durable test in the suite.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from integration import bootstrap

bootstrap.ensure_module_paths()

from integration.app_wiring import build_app  # noqa: E402
from integration.paths import REPO_ROOT  # noqa: E402

DUMMY_GENERATOR_DIR = REPO_ROOT / "modules" / "dummy-data-generator"
DATA_MONITOR_SRC = REPO_ROOT / "modules" / "data-monitor" / "src"


def _import_data_monitor_repository():
    src = str(DATA_MONITOR_SRC)
    if src not in sys.path:
        sys.path.insert(0, src)
    from data_monitor.repository import ReadOnlyJsonRepository

    return ReadOnlyJsonRepository


def test_main_app_dummy_generator_and_data_monitor_see_the_same_data(tmp_path):
    sample_path = tmp_path / "samples.json"
    order_path = tmp_path / "orders.json"
    production_queue_path = tmp_path / "production_queue.json"

    app = build_app(sample_path=sample_path, order_path=order_path, production_queue_path=production_queue_path)
    app.sample_controller.register("S-701", "메인앱시료", 1.0, 0.9)
    order = app.order_controller.place_order("S-701", "고객사", 5)
    app.approval_controller.reject(order["orderId"])  # REJECTED-only-in-data-monitor case

    subprocess.run(
        [sys.executable, "run.py", "--samples", "4", "--orders", "4", "--data-dir", str(tmp_path)],
        cwd=DUMMY_GENERATOR_DIR,
        check=True,
    )

    # Main app (fresh instance, simulating a restart) sees the generator's additions.
    app_after = build_app(sample_path=sample_path, order_path=order_path, production_queue_path=production_queue_path)
    sample_ids_from_app = {s["id"] for s in app_after.sample_controller.list_all()}
    assert "S-701" in sample_ids_from_app
    assert len(sample_ids_from_app) == 5  # 1 registered + 4 generated

    ReadOnlyJsonRepository = _import_data_monitor_repository()
    monitor_repo = ReadOnlyJsonRepository(str(tmp_path))
    sample_ids_from_monitor = {s.id for s in monitor_repo.list_samples()}
    order_ids_from_monitor = {o.order_id for o in monitor_repo.list_orders()}

    assert sample_ids_from_monitor == sample_ids_from_app
    assert order["orderId"] in order_ids_from_monitor
    rejected = next(o for o in monitor_repo.list_orders() if o.order_id == order["orderId"])
    assert rejected.status == "REJECTED"  # data-monitor surfaces REJECTED, unlike the main console's monitoring menu
