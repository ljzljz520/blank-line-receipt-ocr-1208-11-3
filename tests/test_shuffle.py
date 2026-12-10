"""40 张样本 × 8 轮打乱重排：短票插进长票队列中间一起跑批。"""

import random
import unittest

from receiptkit.pipeline import run_batch
from receiptkit.queue import BatchQueue
from receiptkit.samples import build_samples


class ShuffleRoundsTests(unittest.TestCase):
    ROUNDS = 8

    def test_eight_rounds_shuffled_batches_keep_order_and_numbering(self):
        samples = build_samples()
        by_id = {s.ticket.ticket_id: s for s in samples}
        shorts = samples[:6]
        longs = samples[6:]

        for round_no in range(self.ROUNDS):
            rng = random.Random(9000 + round_no)
            order = list(samples)
            rng.shuffle(order)

            queue = BatchQueue()
            for sample in order:
                queue.append_ticket(sample.ticket)

            # 每轮把 3 张短票再劈插到不同长票的中间段（短票在队列中重复出现）。
            chosen_shorts = rng.sample(shorts, 3)
            long_segments = [
                i for i, seg in enumerate(queue.segments)
                if seg.ticket.ticket_id not in {s.ticket.ticket_id for s in shorts}
            ]
            used_segments = rng.sample(long_segments, 3)
            for short, seg_idx in zip(chosen_shorts, used_segments):
                seg = queue.segments[seg_idx]
                cut = rng.randint(1, seg.length - 1)
                queue.split_and_insert(seg_idx, cut, short.ticket)

            results = list(run_batch(queue))

            # 按队列 group 归集：每个 group 是一张独立单据（劈分长票两段共享一个 group）。
            per_group: dict[int, list] = {}
            per_ticket: dict[str, list] = {}
            group_ticket: dict[int, str] = {}
            for result in results:
                per_ticket.setdefault(result.ticket_id, []).append(result)
            for group, ticket, _line in queue.stream():
                group_ticket[group] = ticket.ticket_id
            for result, (group, _ticket, _line) in zip(results, queue.stream()):
                per_group.setdefault(group, []).append(result)

            self.assertEqual(len(per_ticket), len(samples))
            for group, rows in per_group.items():
                sample = by_id[group_ticket[group]]
                # 组内行序严格递增（劈分长票跨段也不回零、不重复）。
                indices = [r.provenance.line_index for r in rows]
                self.assertEqual(indices, sorted(indices))
                self.assertEqual(len(indices), len(set(indices)))

                numbered = [r for r in rows if r.is_item_line]
                self.assertEqual(
                    [r.item_no for r in numbered], list(range(1, len(numbered) + 1))
                )
                self.assertEqual([r.text for r in numbered], list(sample.expected_items))

            # 被劈插的短票出现两次，商品行总数也对应翻倍。
            inserted_ids = {s.ticket.ticket_id for s in chosen_shorts}
            for ticket_id, rows in per_ticket.items():
                sample = by_id[ticket_id]
                multiplier = 2 if ticket_id in inserted_ids else 1
                self.assertEqual(
                    sum(1 for r in rows if r.is_item_line),
                    len(sample.expected_items) * multiplier,
                )

    def test_rounds_are_distinct_arrangements(self):
        # 8 轮的队列排列必须互不相同，确保真的在“打乱重排”。
        samples = build_samples()
        signatures = set()
        for round_no in range(self.ROUNDS):
            rng = random.Random(9000 + round_no)
            order = [s.ticket.ticket_id for s in samples[6:]]
            rng.shuffle(order)
            signatures.add(tuple(order))
        self.assertEqual(len(signatures), self.ROUNDS)


if __name__ == "__main__":
    unittest.main()
