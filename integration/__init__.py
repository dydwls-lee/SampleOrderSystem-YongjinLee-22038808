"""Integration layer for SampleOrderSystem.

This package is the root repository's own code (not a submodule). It
wires the four independently-developed submodules under `modules/`
together via `PYTHONPATH`-style path injection and adapter classes, per
the decision recorded in docs/DECISIONS.md
("4개 서브모듈을 하나의 실행 앱으로 묶는 방식").
"""
