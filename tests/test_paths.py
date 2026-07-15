"""Tests for integration.paths — fixed, repo-root-relative storage paths.

Decision (docs/DECISIONS.md): the data storage path must be pinned to a
fixed location under this repo, independent of the process's current
working directory (not env-var configurable).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _print_paths_from_cwd(cwd: Path) -> str:
    """Run a fresh interpreter with the given CWD and print the resolved paths.

    A fresh subprocess is required (not just os.chdir + reimport in-process)
    because the module computes its paths once at import time from
    ``Path(__file__)``, and Python caches modules in ``sys.modules`` — the
    only way to prove CWD-independence is a clean process per CWD.
    """
    code = (
        "import sys; "
        f"sys.path.insert(0, r'{REPO_ROOT}'); "
        "from integration import paths; "
        "print(paths.SAMPLES_PATH); "
        "print(paths.ORDERS_PATH)"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


def test_paths_are_absolute():
    from integration import paths

    assert paths.SAMPLES_PATH.is_absolute()
    assert paths.ORDERS_PATH.is_absolute()


def test_paths_anchored_under_repo_root():
    from integration import paths

    assert paths.SAMPLES_PATH == REPO_ROOT / "data" / "samples.json"
    assert paths.ORDERS_PATH == REPO_ROOT / "data" / "orders.json"


def test_paths_resolve_identically_regardless_of_cwd(tmp_path):
    out_from_repo_root = _print_paths_from_cwd(REPO_ROOT)
    out_from_tmp_dir = _print_paths_from_cwd(tmp_path)

    assert out_from_repo_root == out_from_tmp_dir
    assert str(REPO_ROOT / "data" / "samples.json") in out_from_repo_root
