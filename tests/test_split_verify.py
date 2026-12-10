"""人工核销：实际入账、待认领份额、行图位置三联核对与防作弊识别。"""

import unittest

from receiptkit.model import LineResult
from receiptkit.pipeline import run_standalone
from receiptkit.split import (
    SplitApp,
    build_priced_ticket,
    describe_report,
    find_duplicate_numbers,
    reconcile_paid_total,
    suggest_owner,
)


class VerificationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ticket = build_priced_ticket(
            "V1", [1200, 3400, 560, 780, 2100], discount_cents=330, seed=21
        )
        self.results = run_standalone(self.ticket)
        self.app = SplitApp()
        self.app.load_results(self.results, "V1")

    def test_report_covers_booked_pending_and_line_locations(self):
        self.app.claim(1, "alice")
        self.app.claim(2, "bob")
        self.app.confirm("alice")
        report = self.app.verify(self.ticket, self.results)

        self.assertEqual(report.ticket_id, "V1")
        # 实际入账含全部已认领份额；锁死额只算签认部分。
        self.assertEqual(report.booked_cents, self.app.session.booked_total())
        self.assertEqual(
            report.locked_cents, self.app.session.locks["alice"].cents
        )
        self.assertEqual(report.pending_cents, self.app.session.total_remaining())
        self.assertEqual(
            report.booked_plus_pending, self.app.session.payable_total()
        )
        # 未重新识读时，应付总额就是票面实付。
        self.assertEqual(
            self.app.session.payable_total(),
            self.app.session.view.paid_cents,
        )
        # 每行都带物理行号与区域，可点回行图位置。
        self.assertEqual(len(report.locations), 5)
        for loc in report.locations:
            self.assertGreaterEqual(loc.region.bottom, loc.region.top)
            self.assertEqual(loc.line_index,
                             self.app.session.view.line(loc.item_no).line_index)
        # 文本视图可渲染，供人工核验。
        self.assertIn("V1", describe_report(report))

    def test_deliberately_omitted_line_is_detected(self):
        # 分账视图建立在一份故意删掉第 4 行的识读流上。
        tampered = [r for r in self.results if r.item_no != 4]
        app = SplitApp()
        app.load_results(tampered, "V1")
        report = app.verify(self.ticket, tampered)
        self.assertEqual(report.omitted_numbers, (4,))

    def test_wrong_dedup_is_detected_and_rejected_at_build(self):
        flow = list(self.results)
        target = next(r for r in flow if r.item_no == 1)
        flow.append(
            LineResult(target.ticket_id, target.item_no, target.text + " 重复",
                       target.confidence, target.provenance)
        )
        self.assertEqual(find_duplicate_numbers(flow, "V1"), (1,))
        with self.assertRaises(ValueError):
            SplitApp().load_results(flow, "V1")

    def test_reference_owner_suggestion_is_deterministic_same_ticket(self):
        # 同名商品行：alice 认领过“同款”，未认领行优先推荐 alice。
        self.app.claim(1, "alice")
        self.app.claim(2, "bob")
        first = suggest_owner(self.app.session, 3)
        second = suggest_owner(self.app.session, 3)
        self.assertEqual(first, second)  # 同票同状态确定性
        self.assertIn(first, ("alice", "bob"))

        # 核销报告只对仍有剩余的行给参考归属。
        report = self.app.verify(self.ticket, self.results)
        self.assertIn(3, report.suggestions)
        self.assertNotIn(1, report.suggestions)

    def test_suggestion_prefers_same_product_then_lowest_payable(self):
        # 没有同名商品时，推荐当前应付最少的团员。
        self.app.claim(1, "alice")  # alice 担一行
        self.app.claim(2, "bob")
        self.app.claim(3, "bob")    # bob 担两行、应付更高
        owner = suggest_owner(self.app.session, 4)
        self.assertEqual(owner, "alice")

    def test_reconcile_matches_paid_exactly_after_full_settlement(self):
        members = ["alice", "bob", "carol"]
        for i, row in enumerate(self.app.last_snapshot.rows, start=1):
            if i == 5:
                self.app.share(i, members)
            else:
                self.app.claim(i, members[i % 3])
        for member in members:
            self.app.confirm(member)
        self.assertTrue(reconcile_paid_total(self.app.session))
        self.assertEqual(
            sum(r.cents for r in self.app.session.locks.values()),
            self.app.session.view.paid_cents,
        )

    def test_reconcile_fails_while_share_remains_unclaimed(self):
        self.app.claim(1, "alice")
        self.app.confirm("alice")
        self.assertFalse(reconcile_paid_total(self.app.session))


if __name__ == "__main__":
    unittest.main()
