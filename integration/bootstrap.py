"""Adds the console-mvc / data-persistence submodule source roots to
``sys.path`` so their packages become importable.

Decision (docs/DECISIONS.md, "4개 서브모듈을 하나의 실행 앱으로 묶는 방식",
option C): submodules are referenced via `PYTHONPATH`-style path injection
— no `pip install -e`, no vendoring/copying of submodule code. The two
submodules the integration layer imports from expose their packages
directly at their repo roots:

- ``modules/console-mvc/`` -> ``model``, ``controller``, ``view``, ``app``
- ``modules/data-persistence/`` -> ``data_persistence``

Anything in this integration package that imports from those packages
must call :func:`ensure_module_paths` first (or import this module, which
calls it at import time as a convenience/safety net).
"""

from __future__ import annotations

import sys
from pathlib import Path

from integration.paths import REPO_ROOT

_MODULE_ROOTS = (
    REPO_ROOT / "modules" / "console-mvc",
    REPO_ROOT / "modules" / "data-persistence",
)


def ensure_module_paths() -> None:
    """Idempotently add both submodule roots to the front of sys.path."""
    for root in _MODULE_ROOTS:
        root_str = str(root)
        if root_str not in sys.path:
            sys.path.insert(0, root_str)


ensure_module_paths()
