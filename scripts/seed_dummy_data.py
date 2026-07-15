"""Dev-only convenience tool: seed data/ with scenario data for reviewing
a specific docs/STEPS.md step.

NOT part of the production app — this is a local manual-QA aid so the
human partner can run one command and immediately have the right kind
of data in place before checking a step's checklist (e.g. a production
job actually queued and pending, not just random dummy records).

Each seed RESETS the data/ directory first (deletes samples.json,
orders.json, production_queue.json) so runs are reproducible — this
only ever touches the gitignored data/ directory, never source code.

Usage:
    python scripts/seed_dummy_data.py <step-name>
    python scripts/seed_dummy_data.py --list
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
DUMMY_GENERATOR_DIR = REPO_ROOT / "modules" / "dummy-data-generator"

sys.path.insert(0, str(REPO_ROOT))

from integration.app_wiring import build_app  # noqa: E402


def _reset_data_dir() -> None:
    if DATA_DIR.exists():
        shutil.rmtree(DATA_DIR)
    DATA_DIR.mkdir(parents=True)


def _run_dummy_generator(samples: int, orders: int) -> None:
    subprocess.run(
        [sys.executable, "run.py", "--samples", str(samples), "--orders", str(orders), "--data-dir", str(DATA_DIR)],
        cwd=DUMMY_GENERATOR_DIR,
        check=True,
    )


def seed_step2_4() -> None:
    """Step 2-4 (생산라인 조회 + 생산완료 자동전이): a random baseline plus
    TWO real PRODUCING jobs driven through the actual approve() flow, so
    the production queue has one CURRENT job and one PENDING job (not
    just random dummy records, which never create real queue entries).
    """
    _reset_data_dir()
    _run_dummy_generator(samples=5, orders=8)

    app = build_app()

    app.sample_controller.register("S-900", "데모용 재고부족 시료1", 1.5, 0.6)
    order1 = app.order_controller.place_order("S-900", "데모고객1", 20)
    result1 = app.approval_controller.approve(order1["orderId"])
    print(f"현재(current) job: {order1['orderId']} -> {result1['status']}, job={result1.get('job')}")

    app.sample_controller.register("S-901", "데모용 재고부족 시료2", 1.0, 0.5)
    order2 = app.order_controller.place_order("S-901", "데모고객2", 10)
    result2 = app.approval_controller.approve(order2["orderId"])
    print(f"대기(pending) job: {order2['orderId']} -> {result2['status']}, job={result2.get('job')}")

    print(f"\nStep 2-4 시드 완료: 큐 길이 {len(app.production_queue)} (현재 1 + 대기 1)")


def seed_step2_5() -> None:
    """Step 2-5 (출고 처리): a random baseline plus a real CONFIRMED order
    ready for release, and a still-RESERVED order that must NOT show up
    in the "CONFIRMED 목록" — driven through the actual approve() flow
    (not raw JSON), so the underlying order/sample state is genuine.
    """
    _reset_data_dir()
    _run_dummy_generator(samples=5, orders=8)

    app = build_app()

    # Registration always starts stock at 0 (no stock field on the 등록
    # screen); bump it directly here to simulate pre-existing inventory,
    # same convention already used elsewhere in this project's tests.
    app.sample_controller.register("S-950", "출고 대기 시료", 1.0, 0.9)
    sample = app.sample_repo.get("S-950")
    sample.stock = 50
    app.sample_repo.update(sample)

    order_ready = app.order_controller.place_order("S-950", "출고데모고객", 10)
    result_ready = app.approval_controller.approve(order_ready["orderId"])
    print(f"CONFIRMED 준비(출고 가능): {order_ready['orderId']} -> {result_ready['status']}")

    order_not_ready = app.order_controller.place_order("S-950", "출고데모고객2", 5)
    print(f"RESERVED 유지(출고 목록에 안 보여야 함): {order_not_ready['orderId']} -> {order_not_ready['status']}")

    print(f"\nStep 2-5 시드 완료: CONFIRMED 1건({order_ready['orderId']}), RESERVED 1건({order_not_ready['orderId']})")


SEEDS = {
    "step2-4": seed_step2_4,
    "step2-5": seed_step2_5,
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", nargs="?", choices=sorted(SEEDS), help="어느 스텝의 시드를 실행할지")
    parser.add_argument("--list", action="store_true", help="사용 가능한 스텝 이름 목록 출력")
    args = parser.parse_args()

    if args.list or args.step is None:
        print("사용 가능한 스텝:", ", ".join(sorted(SEEDS)))
        return

    SEEDS[args.step]()


if __name__ == "__main__":
    main()
