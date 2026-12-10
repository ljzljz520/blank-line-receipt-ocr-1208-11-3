"""逐行认领、公共开销合分、签认锁定与取消认领的状态机测试。"""

import unittest

from receiptkit.pipeline import run_standalone
from receiptkit.split import (
    ClaimError,
    HeadlessSplitAdapter,
    SplitApp,
    build_priced_ticket,
    build_short_ticket,
    equal_split,
)


class ClaimTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ticket = build_priced_ticket(
            "T1", [1000, 2000, 3000, 4000], discount_cents=250, seed=11
        )
        self.results = run_standalone(self.ticket)
        self.app = SplitApp(HeadlessSplitAdapter())
        self.app.load_results(self.results, "T1")

    def test_individual_claim_covers_line_and_updates_remaining(self):
        session = self.app.session
        self.assertEqual(session.total_remaining(), session.view.paid_cents)
        self.app.claim(1, "alice")
        self.assertEqual(session.remaining_on_line(1), 0)
        self.assertEqual(
            session.total_remaining(),
            session.view.paid_cents - session.line_amount(1),
        )
        self.assertEqual(session.payable("alice"), session.line_amount(1))

    def test_shared_expense_splits_evenly_with_penny_assigned_in_order(self):
        # 该行折扣后应付按三人均摊，零头按名单顺序补给第一人。
        amount = self.app.session.line_amount(1)
        self.app.share(1, ["alice", "bob", "carol"])
        stakes = self.app.session._states[1].stakes
        self.assertEqual(sum(stakes.values()), amount)
        expected = equal_split(amount, 3)
        self.assertEqual(list(stakes.values()), expected)
        self.assertEqual(max(stakes.values()) - min(stakes.values()) <= 1, True)

    def test_overlapping_claims_are_rejected_first_writer_wins(self):
        self.app.claim(2, "alice")
        with self.assertRaises(ClaimError):
            self.app.claim(2, "bob")
        # 首位认领者不受影响。
        self.assertIn("alice", self.app.session._states[2].stakes)
        self.assertNotIn("bob", self.app.session._states[2].stakes)

    def test_claim_is_idempotent_for_same_member(self):
        self.app.claim(3, "alice")
        self.app.claim(3, "alice")  # 再点一次不报错、不重复占额
        self.assertEqual(
            self.app.session._states[3].stakes, {"alice": self.app.session.line_amount(3)}
        )

    def test_cancel_returns_share_to_remaining_and_can_be_reclaimed(self):
        self.app.claim(2, "bob")
        amount = self.app.session.line_amount(2)
        self.app.release(2, "bob")
        self.assertEqual(self.app.session.remaining_on_line(2), amount)
        self.assertEqual(self.app.session.payable("bob"), 0)
        self.app.claim_portion(2, "carol", amount)
        self.assertEqual(self.app.session.remaining_on_line(2), 0)

    def test_cancel_shared_line_only_releases_quitting_member_share(self):
        self.app.share(1, ["alice", "bob", "carol"])
        before = dict(self.app.session._states[1].stakes)
        self.app.release(1, "carol")
        remaining = self.app.session.remaining_on_line(1)
        self.assertEqual(remaining, before["carol"])
        self.assertEqual(self.app.session._states[1].stakes["alice"], before["alice"])
        self.assertEqual(self.app.session._states[1].stakes["bob"], before["bob"])

    def test_confirm_locks_payable_and_line_numbers(self):
        self.app.claim(1, "alice")
        self.app.claim(3, "alice")
        record = self.app.confirm("alice")
        self.assertEqual(record.cents, self.app.session.payable("alice"))
        self.assertEqual(record.line_numbers, (1, 3))
        with self.assertRaises(ClaimError):
            self.app.release(1, "alice")  # 锁死后不能取消
        with self.assertRaises(ClaimError):
            self.app.claim(2, "alice")  # 锁死后不能再认领

    def test_locked_line_rejects_any_modification(self):
        self.app.claim(1, "alice")
        self.app.confirm("alice")
        with self.assertRaises(ClaimError):
            self.app.share(1, ["bob", "carol"])
        with self.assertRaises(ClaimError):
            self.app.claim(1, "bob")

    def test_double_confirm_rejected(self):
        self.app.claim(1, "alice")
        self.app.confirm("alice")
        with self.assertRaises(ClaimError):
            self.app.confirm("alice")

    def test_confirm_without_claim_rejected(self):
        with self.assertRaises(ClaimError):
            self.app.confirm("nobody")

    def test_short_single_line_ticket_split_flow(self):
        short = build_short_ticket("S1", seed=5)
        app = SplitApp()
        app.load_results(run_standalone(short), "S1")
        self.assertEqual(len(app.last_snapshot.rows), 1)
        app.share(1, ["alice", "bob"])
        app.confirm("alice")
        app.confirm("bob")
        self.assertTrue(app.last_snapshot.settled)
        self.assertEqual(
            app.last_snapshot.booked_total_cents, app.session.view.paid_cents
        )
        self.assertEqual(app.last_snapshot.remaining_total_cents, 0)


if __name__ == "__main__":
    unittest.main()
