"""Fixed data storage paths for the integration layer.

Decision (docs/DECISIONS.md, "data-persistence 기본 저장 경로가 CWD 상대경로" /
"data-persistence 저장 경로 고정 방식"): the `data-persistence` submodule's
default Repository paths (`data/samples.json`, `data/orders.json`) are
relative to the process's current working directory, which is unsafe once
several entrypoints may run from different CWDs. The integration layer
therefore pins these paths to a fixed, absolute location anchored to this
repository's own location on disk — hardcoded, not CWD-relative and not
configurable via environment variables or a config file (decision: option A).

The anchor is this file's own location (`Path(__file__)`), which lives at
a fixed spot inside this repo (`<repo_root>/integration/paths.py`), climbing
one directory up to the repo root. Because the anchor is the source file's
path rather than `Path.cwd()`, the resulting absolute paths are identical no
matter what directory the process was launched from.
"""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = REPO_ROOT / "data"
SAMPLES_PATH = DATA_DIR / "samples.json"
ORDERS_PATH = DATA_DIR / "orders.json"
PRODUCTION_QUEUE_PATH = DATA_DIR / "production_queue.json"
