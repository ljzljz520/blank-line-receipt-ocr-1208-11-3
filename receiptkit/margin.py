"""空白边距调节。

边距是坐标元数据而非像素缓冲：缩放边距只返回一个轻量视图，
同一票面在 0.5x / 1x / 2x 下共享全部 ScanLine，RSS 不随边距增长。
"""

from __future__ import annotations

from dataclasses import dataclass

from .model import Region, TicketImage


@dataclass(frozen=True)
class MarginView:
    ticket: TicketImage
    scale: float

    @classmethod
    def of(cls, ticket: TicketImage, scale: float) -> "MarginView":
        if scale <= 0:
            raise ValueError("边距缩放必须为正数")
        return cls(ticket, scale)

    @property
    def margins(self) -> tuple[int, int, int, int]:
        t = self.ticket
        return (
            round(t.margin_top * self.scale),
            round(t.margin_bottom * self.scale),
            round(t.margin_left * self.scale),
            round(t.margin_right * self.scale),
        )

    @property
    def physical_width(self) -> int:
        _, _, left, right = self.margins
        return self.ticket.width + left + right

    @property
    def physical_height(self) -> int:
        top, bottom, _, _ = self.margins
        content = self.ticket.lines[-1].top + self.ticket.lines[-1].height if self.ticket.lines else 0
        return top + content + bottom

    def physical_region(self, line_index: int) -> Region:
        """逻辑行在缩放后票面上的物理区域（含边距偏移）。"""
        top, _, left, _ = self.margins
        line = self.ticket.lines[line_index]
        base = line.region
        return Region(
            base.top + top,
            base.bottom + top,
            base.left + left,
            base.right + left,
        )
