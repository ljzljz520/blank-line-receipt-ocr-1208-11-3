"""结果列表逐行点回原票真实商品行的溯源闭环。"""

import unittest

from receiptkit.app import BatchReceiptApp
from receiptkit.gui.base import HeadlessAdapter
from receiptkit.samples import build_samples


class ProvenanceTests(unittest.TestCase):
    def test_each_result_row_navigates_to_source_line(self):
        samples = build_samples()
        app = BatchReceiptApp(HeadlessAdapter())
        app.load_tickets([s.ticket for s in samples[:8]])
        short = samples[0].ticket
        app.on_insert_short(short, position=4)  # 短票插进队列中间
        results = app.on_run_batch()

        self.assertTrue(results)
        for row, result in enumerate(results):
            # 经控制器点击，导航记录的是叠加当前边距后的物理区域。
            app.on_result_clicked(result)
            provenance = app.adapter.navigation_log[-1]
            self.assertEqual(provenance.ticket_id, result.ticket_id)
            self.assertEqual(provenance.line_index, result.provenance.line_index)
            view = app.margin_view(result.ticket_id)
            top_margin, _, left_margin, _ = view.margins
            logical = result.provenance.region
            self.assertEqual(provenance.region.top, logical.top + top_margin)
            self.assertEqual(provenance.region.left, logical.left + left_margin)
            self.assertLessEqual(provenance.region.bottom, view.physical_height)
            self.assertLessEqual(provenance.region.right, view.physical_width)

        self.assertEqual(len(app.adapter.navigation_log), len(results))

    def test_item_rows_are_never_blank_lines(self):
        samples = build_samples()
        app = BatchReceiptApp(HeadlessAdapter())
        app.load_tickets([s.ticket for s in samples[:3]])
        results = app.on_run_batch()
        item_rows = [r for r in results if r.is_item_line]
        # 每个商品行的 (票, 商品号) 唯一，点回不会落到空行。
        identities = {(r.ticket_id, r.item_no) for r in item_rows}
        self.assertEqual(len(identities), len(item_rows))
        for result in item_rows:
            source_line = next(
                line for line in next(
                    s.ticket for s in samples if s.ticket.ticket_id == result.ticket_id
                ).lines if line.index == result.provenance.line_index
            )
            self.assertTrue(source_line.is_item)
            self.assertFalse(source_line.blank)


if __name__ == "__main__":
    unittest.main()
