"""Root entrypoint for the integrated 반도체 시료 생산주문관리 시스템 console app.

Bootstraps sys.path (so modules/console-mvc and modules/data-persistence
are importable), builds console-mvc's App wired to the JSON-backed
repository adapters at the fixed, repo-root-anchored data paths, polls
the production-completion scheduler once up front (see
integration/app_wiring.py for the documented v1 hook-point limitation —
console-mvc's own loop is not modified, so the scheduler is otherwise
only re-polled when the production-line or monitoring menu is entered),
and runs the app.
"""

from __future__ import annotations

from integration import bootstrap

bootstrap.ensure_module_paths()

from integration.app_wiring import build_app  # noqa: E402


def main() -> None:
    app = build_app()
    # Startup poll: complete any job that finished production while no
    # one was interacting with the app (e.g. across process restarts).
    app.production_scheduler.check_and_complete()
    try:
        app.run()
    except KeyboardInterrupt:
        # Ctrl+C during a prompt() call would otherwise surface as a raw
        # traceback. All state-changing operations already persist
        # synchronously (data-persistence writes, ProductionScheduler.sync()),
        # so there is nothing left to flush here — just exit cleanly.
        app.io.show("\n프로그램을 종료합니다. (Ctrl+C)")


if __name__ == "__main__":
    main()
