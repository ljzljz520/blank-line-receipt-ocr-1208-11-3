"""分账页 GUI 适配器：与识读窗口同样的可替换适配器模式。

HeadlessSplitAdapter 保留全部交互状态并记录事件，无显示环境也能测；
TkSplitAdapter 在 tkinter 可用时提供真实分账窗口。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..model import Region

if TYPE_CHECKING:
    from .app import SplitSnapshot


class SplitAdapter:
    def bind(self, controller) -> None:
        raise NotImplementedError

    def render_snapshot(self, snapshot: SplitSnapshot) -> None:
        raise NotImplementedError

    def highlight_line(self, ticket_id: str, item_no: int, region: Region) -> None:
        raise NotImplementedError

    def run(self) -> None:
        raise NotImplementedError


@dataclass
class HeadlessSplitAdapter(SplitAdapter):
    """无界面分账适配器：快照与定位事件全部留痕。"""

    snapshots: list[SplitSnapshot] = field(default_factory=list)
    highlights: list[tuple[str, int, Region]] = field(default_factory=list)
    controller: object | None = None

    def bind(self, controller) -> None:
        self.controller = controller

    def render_snapshot(self, snapshot: SplitSnapshot) -> None:
        self.snapshots.append(snapshot)

    def highlight_line(self, ticket_id: str, item_no: int, region: Region) -> None:
        self.highlights.append((ticket_id, item_no, region))

    def run(self) -> None:
        return None
