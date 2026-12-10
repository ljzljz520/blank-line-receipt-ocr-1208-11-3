"""混批队列：支持把短票插到长票队列中间。

队列由有序的 Segment 组成；一张长票可被拆成前后两段，短票段插入中间，
消费时按段顺序流式吐出，票内行序保持不变。

每个段带显式 group 号：同一张票被劈开的两段共享 group（商品号跨段连续），
每次新入队的票拿到新 group（重复插入的短票各自从 1 编号）。
"""

from __future__ import annotations

from dataclasses import dataclass

from .model import TicketImage


@dataclass(frozen=True)
class Segment:
    """队列中的一段：同一张票的一个连续逻辑行区间 [start, end)。"""

    ticket: TicketImage
    start: int
    end: int
    group: int

    def __iter__(self):
        return iter(self.ticket.lines[self.start : self.end])

    @property
    def length(self) -> int:
        return self.end - self.start


class BatchQueue:
    def __init__(self) -> None:
        self._segments: list[Segment] = []
        self._next_group = 0

    def append_ticket(self, ticket: TicketImage) -> None:
        self._segments.append(Segment(ticket, 0, len(ticket.lines), self._next_group))
        self._next_group += 1

    def insert_ticket(self, position: int, short: TicketImage) -> None:
        """把短票作为独立单据插到第 position 个既有段之前。"""
        if not 0 <= position <= len(self._segments):
            raise IndexError("插入位置超出队列范围")
        self._segments.insert(
            position, Segment(short, 0, len(short.lines), self._next_group)
        )
        self._next_group += 1

    def split_and_insert(self, segment_index: int, line_cut: int, short: TicketImage) -> None:
        """在指定段的第 line_cut 行处劈开，短票塞进同一长票的中间。

        长票前后两段保留原 group，短票拿新 group。
        """
        target = self._segments[segment_index]
        if not 0 < line_cut < target.length:
            raise ValueError("劈分点必须落在段内部")
        before = Segment(target.ticket, target.start, target.start + line_cut, target.group)
        after = Segment(target.ticket, target.start + line_cut, target.end, target.group)
        short_seg = Segment(short, 0, len(short.lines), self._next_group)
        self._next_group += 1
        self._segments[segment_index : segment_index + 1] = [before, short_seg, after]

    @property
    def segments(self) -> tuple[Segment, ...]:
        return tuple(self._segments)

    def stream(self):
        """按队列顺序逐行产出 (group, 票, 物理行)，全程不缓冲整批结果。"""
        for segment in self._segments:
            for line in segment:
                yield segment.group, segment.ticket, line
