"""吞吐与峰值 RSS 基准。

目标（两核 CPU）：
- 吞吐 >= 400 行/秒
- 峰值 RSS < 280 MiB，且在票面空白边距翻倍场景下同样满足
建议用 taskset -c 0,1 限定两核运行。
"""

from __future__ import annotations

import argparse
import os
import resource
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from receiptkit.margin import MarginView
from receiptkit.pipeline import run_batch
from receiptkit.queue import BatchQueue
from receiptkit.samples import build_samples

RSS_LIMIT_MIB = 280
THROUGHPUT_LIMIT = 400.0


def _peak_rss_mib() -> float:
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # Linux 上 ru_maxrss 单位为 KiB。
    return usage / 1024.0


def run_benchmark(rounds: int, margin_scale: float) -> tuple[float, float, int]:
    samples = build_samples()
    queue = BatchQueue()
    total_lines = 0
    for _ in range(rounds):
        for sample in samples:
            queue.append_ticket(sample.ticket)
            total_lines += len(sample.ticket.lines)
    # 翻倍边距压力：为每张票建立 2x 视图，确认不产生像素拷贝膨胀。
    for sample in samples:
        MarginView.of(sample.ticket, margin_scale)

    start = time.perf_counter()
    processed = sum(1 for _ in run_batch(queue))  # 流式，不累积结果
    elapsed = time.perf_counter() - start
    assert processed == total_lines
    return total_lines / elapsed, _peak_rss_mib(), total_lines


def main() -> int:
    parser = argparse.ArgumentParser(description="小票批量识读性能基准")
    parser.add_argument("--rounds", type=int, default=8, help="40 张样本重复跑批轮数")
    parser.add_argument("--workers", type=int, default=2, help="目标核数（仅用于报告）")
    args = parser.parse_args()

    print(f"两核目标（workers={args.workers}），{args.rounds} 轮 × 40 张样本")
    ok = True
    for scale in (1.0, 2.0):
        throughput, rss, lines = run_benchmark(args.rounds, scale)
        label = "常规边距" if scale == 1.0 else "边距翻倍"
        print(
            f"[{label}] 行数={lines}  吞吐={throughput:,.0f} 行/秒  "
            f"峰值RSS={rss:.1f} MiB"
        )
        scale_ok = throughput >= THROUGHPUT_LIMIT and rss < RSS_LIMIT_MIB
        print(f"  达标: 吞吐≥400 ({throughput >= THROUGHPUT_LIMIT})  "
              f"RSS<280MiB ({rss < RSS_LIMIT_MIB})")
        ok = ok and scale_ok

    print("总体:", "全部达标 ✅" if ok else "未达标 ❌")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
