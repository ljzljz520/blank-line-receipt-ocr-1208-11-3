"""截断行重叠认领、票面重新识读不回填已付分账的测试。"""

import unittest

from receiptkit.model import LineResult
from receiptkit.pipeline import run_standalone
from receiptkit.split import (
    ClaimError,
    SplitApp,
    build_priced_ticket,
)


class TruncatedAndRereadTests(unittest.TestCase):
    def setUp(self) -> None:
        # 第 3 行金额被裁掉半截：¥30（角分缺失）。
        self.ticket = build_priced_ticket(
            "T1", [1000, 2000, 3000, 4000],
            discount_cents=150, seed=5, truncated_item=3,
        )
        self.results = run_standalone(self.ticket)
        self.app = SplitApp()
        self.app.load_results(self.results, "T1")

    def test_truncated_line_is_still_claimable_with_readable_amount(self):
        line = self.app.session.view.line(3)
        self.assertIn("¥30", line.text)
        self.assertEqual(line.price_cents, 3000)
        self.app.claim(3, "alice")
        self.assertEqual(self.app.session.remaining_on_line(3), 0)

    def test_two_members_overlapping_claim_on_truncated_line(self):
        self.app.claim(3, "alice")
        with self.assertRaises(ClaimError):
            self.app.claim(3, "bob")
        self.app.confirm("alice")
        locked = self.app.session.locks["alice"].cents

        # 票面重新识读一次：截断行补全、整体价格变化。
        reread_ticket = build_priced_ticket(
            "T1", [1100, 2200, 3300, 4400], discount_cents=150, seed=5
        )
        self.app.reread(run_standalone(reread_ticket))

        # 已付分账不回填：锁死的应付额与行号原样保留。
        self.assertEqual(self.app.session.locks["alice"].cents, locked)
        self.assertEqual(self.app.session.locks["alice"].line_numbers, (3,))
        # 冻结行保留旧价格文本，新识读的 ¥33 不覆盖。
        self.assertIn("¥30", self.app.session.view.line(3).text)

    def test_reread_updates_unlocked_lines_but_not_frozen_booked(self):
        self.app.claim(1, "alice")
        self.app.claim(4, "bob")
        self.app.confirm("alice")  # 第 1 行锁死
        frozen_line_1 = self.app.session.line_amount(1)
        old_line_4 = self.app.session.line_amount(4)

        reread_ticket = build_priced_ticket(
            "T1", [1500, 2600, 3800, 5200], discount_cents=200, seed=5
        )
        self.app.reread(run_standalone(reread_ticket))

        # 未锁行跟随新价；冻结行金额分毫不改。
        self.assertEqual(self.app.session.line_amount(1), frozen_line_1)
        self.assertNotEqual(self.app.session.line_amount(4), old_line_4)
        self.assertEqual(self.app.session.view.line(4).price_cents, 5200)
        # 未锁行的认领者自动跟随新价，剩余仍为 0。
        self.assertEqual(self.app.session.remaining_on_line(4), 0)
        self.assertEqual(self.app.session.payable("bob"), self.app.session.line_amount(4))

    def test_reread_keeps_omitted_frozen_line(self):
        self.app.claim(2, "alice")
        self.app.confirm("alice")
        locked = self.app.session.locks["alice"].cents

        # 新识读故意漏掉第 2 行（其余行商品号保持不变）。
        full = run_standalone(
            build_priced_ticket("T1", [1000, 2000, 3000, 4000], discount_cents=150, seed=5)
        )
        kept = [r for r in full if r.item_no != 2]
        self.app.reread(kept)
        # 冻结行即便新流漏识也不丢，入账不变。
        self.assertEqual(self.app.session.locks["alice"].cents, locked)
        self.assertEqual(self.app.session.view.line(2).item_no, 2)

    def test_reread_rejects_inconsistent_duplicate(self):
        reread_ticket = build_priced_ticket(
            "T1", [1100, 2200, 3300, 4400], discount_cents=150, seed=5
        )
        flow = list(run_standalone(reread_ticket))
        target = next(r for r in flow if r.item_no == 1)
        flow.append(
            LineResult(target.ticket_id, target.item_no, target.text + "X",
                       target.confidence, target.provenance)
        )
        with self.assertRaises(ValueError):
            self.app.reread(flow)


if __name__ == "__main__":
    unittest.main()
