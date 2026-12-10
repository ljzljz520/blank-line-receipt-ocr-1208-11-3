"""分账页性能与对账基准。

目标：
- 10 人在页上反复改选，金额刷新 P95 < 120 ms；
- 90 笔含整单折扣、拆不开 1 分零头的账单，分摊之和正好凑齐实付。
"""

from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from receiptkit.pipeline import run_standalone
from receiptkit.split import (
    SplitApp,
    build_complex_bills,
    build_priced_ticket,
    reconcile_paid_total,
)

P95_LIMIT_MS = 120.0
MEMBERS = [f"m{i:02d}" for i in range(10)]


def percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    idx = min(len(sorted_values) - 1, int(pct * len(sorted_values)))
    return sorted_values[idx]


def bench_refresh(rounds: int) -> tuple[float, float]:
    ticket = build_priced_ticket(
        "PERF", [500 + i * 137 for i in range(24)], discount_cents=888, seed=99
    )
    app = SplitApp()
    app.load_results(run_standalone(ticket), "PERF")
    rows = app.last_snapshot.rows

    latencies: list[float] = []
    for round_no in range(rounds):
        row = rows[round_no % len(rows)]
        member = MEMBERS[round_no % len(MEMBERS)]
        start = time.perf_counter()
        try:
            if round_no % 5 == 0:
                app.share(row.item_no, MEMBERS[: 2 + round_no % 6])
            elif round_no % 5 == 1:
                app.release(row.item_no, member)
            else:
                app.claim(row.item_no, member)
        except Exception:
            app.refresh()
        latencies.append((time.perf_counter() - start) * 1000.0)

    latencies.sort()
    return percentile(latencies, 0.50), percentile(latencies, 0.95)


def bench_reconcile() -> tuple[int, int]:
    bills = build_complex_bills(90)
    exact = 0
    for bill in bills:
        app = SplitApp()
        app.load_results(run_standalone(bill), bill.ticket_id)
        for idx, row in enumerate(app.last_snapshot.rows):
            if idx % 4 == 0:
                app.share(row.item_no, MEMBERS[: 3 + idx % 5])
            else:
                app.claim(row.item_no, MEMBERS[idx % len(MEMBERS)])
        for member in app.session.members():
            app.confirm(member)
        if reconcile_paid_total(app.session):
            exact += 1
    return exact, len(bills)


def main() -> int:
    parser = argparse.ArgumentParser(description="拼单分账性能与对账基准")
    parser.add_argument("--rounds", type=int, default=300, help="改选刷新轮数")
    args = parser.parse_args()

    p50, p95 = bench_refresh(args.rounds)
    print(f"[刷新] {args.rounds} 轮 10 人改选  P50={p50:.3f}ms  P95={p95:.3f}ms")
    print(f"  达标: P95<120ms ({p95 < P95_LIMIT_MS})")

    exact, total = bench_reconcile()
    print(f"[对账] {exact}/{total} 笔复杂账单分摊额正好凑齐票面实付")
    print(f"  达标: 全部一分不差 ({exact == total})")

    ok = p95 < P95_LIMIT_MS and exact == total
    print("总体:", "全部达标 ✅" if ok else "未达标 ❌")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
