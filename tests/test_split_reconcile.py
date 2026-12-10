"""90 笔复杂账单一分不差对账，以及 10 人反复改选的刷新性能。"""

import time
import unittest

from receiptkit.pipeline import run_standalone
from receiptkit.split import (
    SplitApp,
    build_complex_bills,
    build_priced_ticket,
)

P95_LIMIT_MS = 120.0
MEMBERS = [f"m{i:02d}" for i in range(10)]


class ReconcileTests(unittest.TestCase):
    def test_ninety_complex_bills_sum_exactly_to_paid(self):
        bills = build_complex_bills(90)
        self.assertEqual(len(bills), 90)
        for bill in bills:
            results = run_standalone(bill)
            app = SplitApp()
            app.load_results(results, bill.ticket_id)
            rows = app.last_snapshot.rows

            # 混合独认与多人合分，覆盖 1 分零头按顺序补的路径。
            for idx, row in enumerate(rows):
                if idx % 4 == 0:
                    app.share(row.item_no, MEMBERS[: 3 + idx % 5])
                else:
                    app.claim(row.item_no, MEMBERS[idx % len(MEMBERS)])

            # 行级分摊之和先必须等于票面实付。
            self.assertEqual(
                sum(r.amount_cents for r in rows),
                app.session.view.paid_cents,
                f"{bill.ticket_id} 行分摊未凑齐实付",
            )
            for member in app.session.members():
                app.confirm(member)
            self.assertTrue(
                app.last_snapshot.settled, f"{bill.ticket_id} 未能凑齐签认"
            )
            # 全部签认后入账即锁死额，且与票面实付一分不差。
            self.assertEqual(
                app.last_snapshot.booked_total_cents,
                app.session.view.paid_cents,
                f"{bill.ticket_id} 入账与实付差了零头",
            )
            self.assertEqual(
                app.last_snapshot.locked_total_cents,
                app.last_snapshot.booked_total_cents,
            )
            self.assertEqual(app.last_snapshot.remaining_total_cents, 0)

    def test_penny_remainders_are_distributed_not_dropped(self):
        # 刻意构造除不尽的合分：1000 分给 3 人、1001 分给 4 人等。
        ticket = build_priced_ticket(
            "P1", [1000, 1001, 999, 1003], discount_cents=7, seed=42
        )
        app = SplitApp()
        app.load_results(run_standalone(ticket), "P1")
        groups = [MEMBERS[:3], MEMBERS[:4], MEMBERS[:6], MEMBERS[:7]]
        for row, group in zip(app.last_snapshot.rows, groups):
            app.share(row.item_no, group)
        for member in app.session.members():
            app.confirm(member)
        self.assertEqual(
            app.last_snapshot.booked_total_cents, app.session.view.paid_cents
        )

    def test_refresh_p95_under_120ms_with_ten_members_reselecting(self):
        ticket = build_priced_ticket(
            "PERF", [500 + i * 137 for i in range(24)],
            discount_cents=888, seed=99,
        )
        app = SplitApp()
        app.load_results(run_standalone(ticket), "PERF")
        rows = app.last_snapshot.rows

        latencies_ms: list[float] = []
        # 10 人反复改选：认领、合分、取消交错，每次都触发整页金额刷新。
        for round_no in range(60):
            row = rows[round_no % len(rows)]
            member = MEMBERS[round_no % len(MEMBERS)]
            start = time.perf_counter()
            if round_no % 5 == 0:
                try:
                    app.share(row.item_no, MEMBERS[: 2 + round_no % 6])
                except Exception:
                    pass
            elif round_no % 5 == 1:
                try:
                    app.release(row.item_no, member)
                except Exception:
                    pass
            else:
                try:
                    app.claim(row.item_no, member)
                except Exception:
                    pass
            latencies_ms.append((time.perf_counter() - start) * 1000.0)

        ordered = sorted(latencies_ms)
        p95 = ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]
        self.assertLess(p95, P95_LIMIT_MS, f"刷新 P95={p95:.2f}ms 超出 120ms")
        # 刷新始终自洽：各行剩余非负，入账+待认领=各行应付之和。
        snap = app.last_snapshot
        self.assertGreaterEqual(snap.remaining_total_cents, 0)
        self.assertEqual(
            snap.booked_total_cents + snap.remaining_total_cents,
            app.session.payable_total(),
        )


if __name__ == "__main__":
    unittest.main()
