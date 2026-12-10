"""混批（带空行长票 + 单行短票交叉）与单票识读的分账一致性。

硬边界：
- 逐项数字分值（置信度）偏差 <= 0.00015；
- 每个人签认单上的行号，与单票走分账流程产出的完全吻合。
"""

import random
import unittest

from receiptkit.pipeline import run_batch, run_standalone
from receiptkit.queue import BatchQueue
from receiptkit.split import (
    SplitApp,
    build_priced_ticket,
    build_short_ticket,
)

TOLERANCE = 0.00015


class SplitParityTests(unittest.TestCase):
    def _build_set(self) -> tuple[list, list]:
        longs = [
            build_priced_ticket(
                f"L{i:02d}",
                [300 + i * 17 + j * 211 for j in range(12)],
                discount_cents=100 + i * 37,
                seed=100 + i,
            )
            for i in range(6)
        ]
        shorts = [build_short_ticket(f"S{i:02d}", seed=700 + i) for i in range(6)]
        return longs, shorts

    def test_mixed_batch_line_amounts_match_standalone(self):
        longs, shorts = self._build_set()
        standalone = {}
        for ticket in longs + shorts:
            for result in run_standalone(ticket):
                standalone[(ticket.ticket_id, result.item_no)] = result

        rng = random.Random(5566)
        queue = BatchQueue()
        for ticket in rng.sample(longs, len(longs)):
            queue.append_ticket(ticket)
        # 短票劈插到长票中间，并让一张短票重复入队。
        queue.split_and_insert(1, 4, shorts[0])
        queue.split_and_insert(3, 2, shorts[1])
        queue.insert_ticket(0, shorts[2])

        mixed = list(run_batch(queue))
        checked = 0
        for result in mixed:
            if not result.is_item_line:
                continue
            key = (result.ticket_id, result.item_no)
            base = standalone[key]
            gap = abs(result.confidence - base.confidence)
            self.assertLessEqual(gap, TOLERANCE, f"{key} 分值偏差 {gap} 超限")
            self.assertEqual(result.text, base.text)
            self.assertEqual(result.provenance.line_index, base.provenance.line_index)
            checked += 1
        self.assertGreater(checked, 0)

    def test_confirmation_line_numbers_identical_to_standalone_flow(self):
        longs, shorts = self._build_set()
        members = ["alice", "bob", "carol", "dave"]

        # 单票走分账的签认单行号基准。
        baseline_numbers: dict[str, dict[str, tuple[int, ...]]] = {}
        for ticket in longs:
            results = run_standalone(ticket)
            app = SplitApp()
            app.load_results(results, ticket.ticket_id)
            for row in app.last_snapshot.rows:
                app.claim(row.item_no, members[row.item_no % len(members)])
            for member in members:
                if member in app.session.members():
                    app.confirm(member)
            baseline_numbers[ticket.ticket_id] = {
                name: app.session.locks[name].line_numbers
                for name in app.session.locks
            }

        # 同一批票混排跑批后再走分账，行号必须逐人吻合。
        rng = random.Random(7788)
        queue = BatchQueue()
        for ticket in rng.sample(longs, len(longs)):
            queue.append_ticket(ticket)
        queue.split_and_insert(2, 5, shorts[0])
        queue.split_and_insert(4, 3, shorts[3])
        mixed = list(run_batch(queue))

        for ticket in longs:
            app = SplitApp()
            app.load_results(mixed, ticket.ticket_id)
            for row in app.last_snapshot.rows:
                app.claim(row.item_no, members[row.item_no % len(members)])
            for member in members:
                if member in app.session.members():
                    app.confirm(member)
            for name, numbers in baseline_numbers[ticket.ticket_id].items():
                self.assertEqual(app.session.locks[name].line_numbers, numbers)
            # 物理行号同样与单票识读一致。
            alone = {r.item_no: r for r in run_standalone(ticket) if r.is_item_line}
            for row in app.last_snapshot.rows:
                self.assertEqual(
                    app.session.view.line(row.item_no).line_index,
                    alone[row.item_no].provenance.line_index,
                )

    def test_blank_lines_never_become_claimable_rows(self):
        ticket = build_priced_ticket("LB", [500, 600, 700, 800, 900], seed=3)
        physical_blanks = sum(1 for line in ticket.lines if line.blank)
        self.assertGreater(physical_blanks, 0)
        app = SplitApp()
        app.load_results(run_standalone(ticket), "LB")
        rows = app.last_snapshot.rows
        self.assertEqual([r.item_no for r in rows], list(range(1, 6)))
        self.assertTrue(all(r.remaining_cents == r.amount_cents for r in rows))


if __name__ == "__main__":
    unittest.main()
