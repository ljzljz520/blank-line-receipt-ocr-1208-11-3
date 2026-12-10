"""批处理流水线：连续商品编号、空行不编号、逐行溯源、流式产出。"""

from __future__ import annotations

from collections.abc import Iterator

from .model import LineResult, Provenance, ScanLine, TicketImage
from .queue import BatchQueue
from .recognize import line_confidence, recognize_line


def _result_for(ticket: TicketImage, line: ScanLine, item_no: int | None) -> LineResult:
    return LineResult(
        ticket_id=ticket.ticket_id,
        item_no=item_no,
        text=recognize_line(line),
        confidence=line_confidence(line),
        provenance=Provenance(ticket.ticket_id, line.index, line.region),
    )


def run_batch(queue: BatchQueue) -> Iterator[LineResult]:
    """消费混批队列。

    商品号按队列中的“单据组”连续计数：同一张票被劈开的相邻段共享一组，
    序号跨段连续；重复入队的短票各成一组，序号各自从 1 开始。
    空行与票头票尾永不编号。
    """
    counters: dict[int, int] = {}
    for group, ticket, line in queue.stream():
        counters.setdefault(group, 0)
        if not line.is_item:
            yield _result_for(ticket, line, None)
            continue
        counters[group] += 1
        yield _result_for(ticket, line, counters[group])


def run_standalone(ticket: TicketImage) -> list[LineResult]:
    """单张独立识读：与混批共用同一纯函数，保证置信度一致。"""
    queue = BatchQueue()
    queue.append_ticket(ticket)
    return list(run_batch(queue))
