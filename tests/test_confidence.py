"""混批与单张独立识读的同行置信度最大差距不得超过 0.0003。"""

import random
import unittest

from receiptkit.model import LineResult
from receiptkit.pipeline import run_batch, run_standalone
from receiptkit.queue import BatchQueue
from receiptkit.samples import build_samples


class ConfidenceInvariantTests(unittest.TestCase):
    TOLERANCE = 0.0003

    def test_confidence_identical_standalone_vs_mixed_batch(self):
        samples = build_samples()
        standalone: dict[tuple[str, int], LineResult] = {}
        for sample in samples:
            for result in run_standalone(sample.ticket):
                standalone[(result.ticket_id, result.provenance.line_index)] = result

        rng = random.Random(4242)
        queue = BatchQueue()
        order = list(samples)
        rng.shuffle(order)
        for sample in order:
            queue.append_ticket(sample.ticket)
        # 再把短票劈插到长票中间，制造真正的混批。
        queue.split_and_insert(10, 3, samples[0].ticket)
        queue.split_and_insert(20, 5, samples[1].ticket)

        max_gap = 0.0
        seen = 0
        for batched in run_batch(queue):
            key = (batched.ticket_id, batched.provenance.line_index)
            alone = standalone[key]
            gap = abs(batched.confidence - alone.confidence)
            max_gap = max(max_gap, gap)
            # 文本也必须逐字一致。
            self.assertEqual(batched.text, alone.text)
            seen += 1

        total_lines = sum(len(s.ticket.lines) + _extra(s, samples[:2]) for s in samples)
        self.assertEqual(seen, total_lines)
        self.assertLessEqual(max_gap, self.TOLERANCE, f"最大置信度差距 {max_gap} 超限")

    def test_confidence_is_deterministic_across_runs(self):
        sample = build_samples()[7]
        first = run_standalone(sample.ticket)
        second = run_standalone(sample.ticket)
        self.assertEqual(
            [r.confidence for r in first], [r.confidence for r in second]
        )


def _extra(sample, inserted):
    # 被劈插的短票在队列中出现两次，结果流里也会出现两份。
    return sum(len(s.ticket.lines) for s in inserted if s is sample)


if __name__ == "__main__":
    unittest.main()
