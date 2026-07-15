"""Wires console-mvc's `App` to the pinned-path data-persistence
repositories via the integration-layer adapters, and swaps in the
order-creation service + production scheduler.

Known architectural limitation (documented per this integration-builder's
brief, not hidden): `App.__init__` (modules/console-mvc/app/main.py) does
not accept injected repositories — it always constructs its own
`InMemorySampleRepository`/`InMemoryOrderRepository` internally — and its
main loop (`App.run`) is not built to be subclassed or hooked for the
production-completion polling described in
docs/DECISIONS.md ("생산완료 트리거 방식", option B). Modifying
console-mvc to add extension points is out of scope for the integration
layer (it must stay untouched). The pragmatic v1 chosen here is to
**re-wire an already-constructed `App` instance after the fact**:

1. Replace `app.sample_repo` / `app.order_repo` with the JSON-backed
   adapters, and rebuild every controller that depends on them —
   necessary because each controller captured the original in-memory
   repository *instances* by reference inside `App.__init__`, so merely
   reassigning `app.sample_repo` would not change what the controllers
   already hold.
2. Replace `app.order_controller` with a thin facade whose
   `place_order(...)` routes through `OrderCreationService` (so the
   '시료 주문' menu gets the explicit referential-integrity check),
   while the underlying real `OrderController` remains reachable via the
   service for anything else that needs it.
3. Monkey-patch the bound `app._production_menu` / `app._monitor_menu`
   methods on the *instance* (not the class, not console-mvc's source)
   so that entering either menu first polls the production scheduler
   once. This is the pragmatic "interaction-driven polling" hook: the
   scheduler is also polled once at process startup (see `run.py`), so
   jobs can complete even before either menu is first opened.

If a cleaner extension point is ever added to console-mvc's `App` (e.g.
a constructor that accepts repositories, or a pluggable pre-menu hook),
this re-wiring step can be deleted in favor of passing things in
directly.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Callable

from integration import bootstrap

bootstrap.ensure_module_paths()

from app.main import App  # noqa: E402
from controller.approval_controller import ApprovalController  # noqa: E402
from controller.history_controller import HistoryController  # noqa: E402
from controller.monitor_controller import MonitorController  # noqa: E402
from controller.order_controller import OrderController  # noqa: E402
from controller.release_controller import ReleaseController  # noqa: E402
from controller.sample_controller import SampleController  # noqa: E402
from controller.summary_controller import SummaryController  # noqa: E402
from data_persistence.order_repository import OrderRepository as DpOrderRepository  # noqa: E402
from data_persistence.sample_repository import SampleRepository as DpSampleRepository  # noqa: E402
from view.console_io import ConsoleIO  # noqa: E402

from integration.adapters import OrderRepositoryAdapter, SampleRepositoryAdapter  # noqa: E402
from integration.order_service import OrderCreationService  # noqa: E402
from integration.paths import ORDERS_PATH, PRODUCTION_QUEUE_PATH, SAMPLES_PATH  # noqa: E402
from integration.production_dashboard import build_rows, render_rows  # noqa: E402
from integration.production_queue_repository import ProductionQueueRepository  # noqa: E402
from integration.production_scheduler import ProductionScheduler  # noqa: E402


class _OrderControllerFacade:
    """Adapts OrderCreationService to the `place_order(...)` call shape
    that `App._place_order` expects, so the '시료 주문' menu is routed
    through the referential-integrity-checking service without any
    change to console-mvc's `App` code.
    """

    def __init__(self, service: OrderCreationService) -> None:
        self._service = service

    def place_order(self, sample_id: str, customer_name: str, quantity: int) -> dict:
        return self._service.create_order(sample_id, customer_name, quantity)


class _ApprovalControllerFacade:
    """Wraps console-mvc's ApprovalController so that, right after a new
    job is enqueued by `approve()`, the production queue snapshot is
    persisted immediately (docs/DECISIONS.md, "생산 큐/스케줄러 상태의
    영속화 부재") — without this, a job approved and then never viewed
    via the production-line menu (which is what polls/syncs) would not
    be written to disk until the next poll, and could still be lost if
    the process exits before that.  The actual serialization logic lives
    entirely in `ProductionScheduler.sync()`; this facade only decides
    *when* to call it.
    """

    def __init__(self, approval_controller: ApprovalController, scheduler: ProductionScheduler) -> None:
        self._approval = approval_controller
        self._scheduler = scheduler

    def list_reserved(self) -> list[dict]:
        return self._approval.list_reserved()

    def preview_approval(self, order_id: str) -> dict:
        # Read-only: no state changes to sync, unlike approve()/reject().
        return self._approval.preview_approval(order_id)

    def approve(self, order_id: str) -> dict:
        result = self._approval.approve(order_id)
        self._scheduler.sync()
        return result

    def reject(self, order_id: str) -> dict:
        return self._approval.reject(order_id)


def build_app(
    io: ConsoleIO | None = None,
    clock: Callable[[], datetime] = datetime.now,
    sample_path: Path | str | None = None,
    order_path: Path | str | None = None,
    production_queue_path: Path | str | None = None,
) -> App:
    """Construct console-mvc's App wired to JSON-backed, pinned-path
    repositories (via the integration adapters) plus the order-creation
    service and production scheduler.

    `sample_path`/`order_path`/`production_queue_path` default to the
    fixed repo-root-anchored paths in `integration.paths`; they are
    exposed as parameters purely so tests can point at a temp directory
    instead.
    """
    app = App(io=io, clock=clock)

    dp_sample_repo = DpSampleRepository(path=sample_path if sample_path is not None else SAMPLES_PATH)
    dp_order_repo = DpOrderRepository(path=order_path if order_path is not None else ORDERS_PATH)
    sample_repo = SampleRepositoryAdapter(dp_sample_repo)
    order_repo = OrderRepositoryAdapter(dp_order_repo)

    app.sample_repo = sample_repo
    app.order_repo = order_repo

    app.sample_controller = SampleController(sample_repo)
    real_order_controller = OrderController(order_repo, sample_repo, clock=clock)
    app.monitor_controller = MonitorController(order_repo, sample_repo)
    app.release_controller = ReleaseController(order_repo)
    app.summary_controller = SummaryController(sample_repo, order_repo, app.production_queue)
    app.history_controller = HistoryController(order_repo)

    order_service = OrderCreationService(real_order_controller, sample_repo)
    app.order_controller = _OrderControllerFacade(order_service)

    # Restore any production queue/timing state persisted from a previous
    # run (docs/DECISIONS.md, "생산 큐/스케줄러 상태의 영속화 부재") before
    # constructing the scheduler, so a PRODUCING order from a prior
    # process still has its job and elapsed-time tracking intact.
    queue_repo = ProductionQueueRepository(
        path=production_queue_path if production_queue_path is not None else PRODUCTION_QUEUE_PATH
    )
    loaded_jobs, loaded_cursor, loaded_credited_units = queue_repo.load_snapshot()
    for loaded_job in loaded_jobs:
        app.production_queue.enqueue(loaded_job)

    scheduler = ProductionScheduler(
        app.production_queue, order_repo, sample_repo, clock=clock, queue_repository=queue_repo
    )
    scheduler.restore_state(cursor=loaded_cursor, credited_units=loaded_credited_units)

    real_approval_controller = ApprovalController(order_repo, sample_repo, app.production_queue)
    app.approval_controller = _ApprovalControllerFacade(real_approval_controller, scheduler)

    _hook_scheduler_into_menus(app, scheduler, order_repo, sample_repo)
    app.production_scheduler = scheduler  # exposed for the startup poll in run.py

    return app


def _hook_scheduler_into_menus(
    app: App,
    scheduler: ProductionScheduler,
    order_repo: OrderRepositoryAdapter,
    sample_repo: SampleRepositoryAdapter,
) -> None:
    # Decision (docs/DECISIONS.md, "생산라인 조회 화면 상세화"): the production
    # menu is fully replaced (not just poll-then-delegate) with a detailed
    # dashboard, since the enrichment (order quantity, live stock, shortage,
    # estimated completion) needs data console-mvc's own menu doesn't have
    # access to. The menu shape (prompt text, "0.뒤로가기") intentionally
    # mirrors console-mvc's original for a consistent UX.
    def production_menu_with_dashboard() -> None:
        while True:
            scheduler.check_and_complete()
            app.io.show("[생산라인 조회] 1.현황 조회(상세) 0.뒤로가기")
            choice = app.io.prompt("선택: ")
            if choice == "0":
                return
            if choice == "1":
                rows = build_rows(app.production_queue, order_repo, sample_repo, scheduler)
                app.io.show(render_rows(rows))
            else:
                app.io.show_error("올바른 메뉴 번호를 입력하세요.")

    original_monitor_menu = app._monitor_menu

    def monitor_menu_with_poll() -> None:
        scheduler.check_and_complete()
        return original_monitor_menu()

    # BUG FIX (found via manual QA, see test_app_wiring.py's
    # test_main_menu_dispatch_uses_the_patched_production_and_monitor_menus):
    # `App.__init__` builds `self._main_actions = {"5": self._production_menu,
    # "4": self._monitor_menu, ...}`, capturing the BOUND METHOD REFERENCE at
    # that point. Merely reassigning the instance attributes below
    # (`app._production_menu = ...`) does NOT retroactively update
    # `_main_actions`, which still holds the old references — so the real
    # menu dispatch path (`App.run()`, which looks up actions via
    # `_main_actions`) would silently keep running console-mvc's original
    # menus. Both the instance attribute AND the `_main_actions` entry must
    # be updated for the patch to actually take effect through `app.run()`.
    app._production_menu = production_menu_with_dashboard
    app._main_actions["5"] = production_menu_with_dashboard

    app._monitor_menu = monitor_menu_with_poll
    app._main_actions["4"] = monitor_menu_with_poll
