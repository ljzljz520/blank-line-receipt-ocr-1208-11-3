"""识读应用控制器：把边距调节、插队、跑批、点回原票串成一个交互流程。"""

from __future__ import annotations

from .gui.base import GuiAdapter, HeadlessAdapter
from .margin import MarginView
from .model import LineResult, TicketImage
from .pipeline import run_batch
from .queue import BatchQueue


class BatchReceiptApp:
    def __init__(self, adapter: GuiAdapter | None = None) -> None:
        self.adapter = adapter or HeadlessAdapter()
        self.adapter.bind(self)
        self._queue = BatchQueue()
        self._tickets: list[TicketImage] = []
        self._margin_views: dict[str, MarginView] = {}
        self._margin_scale = 1.0
        self._results: list[LineResult] = []

    def load_tickets(self, tickets: list[TicketImage]) -> None:
        self._tickets = list(tickets)
        self._queue = BatchQueue()
        self._margin_views = {t.ticket_id: MarginView.of(t, self._margin_scale) for t in self._tickets}
        for ticket in self._tickets:
            self._queue.append_ticket(ticket)

    def on_margin_changed(self, scale: float) -> None:
        self._margin_scale = scale
        # 只重建轻量视图，ScanLine 光栅全程共享，不发生像素拷贝。
        self._margin_views = {t.ticket_id: MarginView.of(t, scale) for t in self._tickets}

    def margin_view(self, ticket_id: str) -> MarginView:
        return self._margin_views[ticket_id]

    def on_insert_short(self, short: TicketImage | None = None, position: int | None = None) -> None:
        """把短票插到队列中间；未指定时取队列中点。"""
        if short is None:
            raise ValueError("需要指定要插入的短票")
        pos = len(self._queue.segments) // 2 if position is None else position
        self._queue.insert_ticket(pos, short)
        self._margin_views.setdefault(short.ticket_id, MarginView.of(short, self._margin_scale))

    def on_run_batch(self) -> list[LineResult]:
        self._results = list(run_batch(self._queue))
        self.adapter.render_results(self._results)
        return self._results

    def on_result_clicked(self, result: LineResult) -> None:
        """点回原票：在对应票面的边距视图上定位真实物理区域。"""
        view = self._margin_views[result.ticket_id]
        physical = view.physical_region(result.provenance.line_index)
        from .model import Provenance

        located = Provenance(result.ticket_id, result.provenance.line_index, physical)
        self.adapter.highlight_provenance(located)

    def launch(self) -> None:
        self.adapter.run()
