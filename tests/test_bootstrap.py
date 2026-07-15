"""Tests for integration.bootstrap — PYTHONPATH-style module wiring.

Decision (docs/DECISIONS.md, "4개 서브모듈을 하나의 실행 앱으로 묶는 방식",
option C): submodule source roots are added to sys.path rather than
pip-installed or vendored, so the submodules' own packages (`model`,
`controller`, `view`, `app`, `data_persistence`) become importable without
any code changes inside modules/.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_ensure_module_paths_adds_both_submodule_roots():
    from integration import bootstrap

    bootstrap.ensure_module_paths()

    assert str(REPO_ROOT / "modules" / "console-mvc") in sys.path
    assert str(REPO_ROOT / "modules" / "data-persistence") in sys.path


def test_ensure_module_paths_is_idempotent():
    from integration import bootstrap

    bootstrap.ensure_module_paths()
    before = len(sys.path)
    bootstrap.ensure_module_paths()
    after = len(sys.path)

    assert before == after


def test_console_mvc_and_data_persistence_packages_become_importable():
    from integration import bootstrap

    bootstrap.ensure_module_paths()

    import model.sample  # noqa: F401
    import data_persistence.models  # noqa: F401
