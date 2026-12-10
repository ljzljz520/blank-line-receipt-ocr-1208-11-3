"""空行绝不编号、商品序号连续且与真实条目一一对应。"""

import unittest

from receiptkit.pipeline import run_standalone
from receiptkit.samples import build_samples


class NumberingTests(unittest.TestCase):
    def test_blank_lines_never_numbered_and_items_continuous(self):
        for sample in build_samples():
            results = run_standalone(sample.ticket)
            items = [r for r in results if r.is_item_line]
            blanks = [r for r in results if r.is_blank]
            non_item_text = [r for r in results if not r.is_item_line and not r.is_blank]

            # 样本含空行，且空行没有商品号、没有文本。
            self.assertTrue(blanks, f"{sample.ticket.ticket_id} 样本应包含空行")
            for blank in blanks:
                self.assertIsNone(blank.item_no)
                self.assertEqual(blank.text, "")

            # 票头票尾同样不占商品号。
            self.assertTrue(non_item_text)
            for row in non_item_text:
                self.assertIsNone(row.item_no)

            # 商品号从 1 开始严格连续，与真实条目一一对应。
            self.assertEqual([r.item_no for r in items], list(range(1, len(items) + 1)))
            self.assertEqual(len(items), len(sample.expected_items))
            for result, expected in zip(items, sample.expected_items):
                self.assertEqual(result.text, expected)

    def test_blank_line_count_matches_ticket(self):
        for sample in build_samples():
            results = run_standalone(sample.ticket)
            physical_blanks = sum(1 for line in sample.ticket.lines if line.blank)
            self.assertEqual(sum(1 for r in results if r.is_blank), physical_blanks)


if __name__ == "__main__":
    unittest.main()
