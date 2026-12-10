"""边距缩放（含翻倍）行为与峰值内存约束。"""

import tracemalloc
import unittest

from receiptkit.margin import MarginView
from receiptkit.pipeline import run_batch, run_standalone
from receiptkit.queue import BatchQueue
from receiptkit.samples import build_samples


class MarginAndMemoryTests(unittest.TestCase):
    def test_doubled_margin_only_changes_coordinates_not_content(self):
        sample = build_samples()[10]
        ticket = sample.ticket
        normal = MarginView.of(ticket, 1.0)
        doubled = MarginView.of(ticket, 2.0)
        half = MarginView.of(ticket, 0.5)

        self.assertEqual(tuple(2 * m for m in normal.margins), doubled.margins)
        # 内容区域在不同边距下完全一致，变化的只是物理偏移。
        for line in ticket.lines:
            n = normal.physical_region(line.index)
            d = doubled.physical_region(line.index)
            self.assertEqual(n.left - normal.margins[2], d.left - doubled.margins[2])
            self.assertEqual(n.top - normal.margins[0], d.top - doubled.margins[0])
        self.assertGreater(doubled.physical_width, normal.physical_width)
        self.assertGreater(half.physical_height, 0)

    def test_doubled_margin_does_not_change_recognition(self):
        sample = build_samples()[10]
        baseline = run_standalone(sample.ticket)
        # 翻倍边距只动视图元数据，识读结果与置信度保持不变。
        MarginView.of(sample.ticket, 2.0)
        again = run_standalone(sample.ticket)
        self.assertEqual(
            [(r.text, r.confidence, r.item_no) for r in baseline],
            [(r.text, r.confidence, r.item_no) for r in again],
        )

    def test_streaming_peak_memory_under_budget_with_doubled_margins(self):
        samples = build_samples()
        for sample in samples:
            MarginView.of(sample.ticket, 2.0)  # 翻倍边距压力场景

        def drain():
            queue = BatchQueue()
            for sample in samples:
                queue.append_ticket(sample.ticket)
            count = 0
            for _ in run_batch(queue):  # 流式消费，不保留整批结果
                count += 1
            return count

        tracemalloc.start()
        count = drain()
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        self.assertGreater(count, 0)
        # Python 对象层峰值远低于 280 MiB 的进程 RSS 预算，留足解释器余量。
        self.assertLess(peak, 64 * 1024 * 1024, f"流式峰值 {peak} 字节过高")


if __name__ == "__main__":
    unittest.main()
