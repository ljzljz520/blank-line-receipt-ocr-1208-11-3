"""分账页 tkinter 窗口适配器：仅在运行环境装了 tkinter 时才导入。"""

from __future__ import annotations

from ..model import Region
from .app import SplitSnapshot
from .money import format_cents
from .gui import SplitAdapter


class TkSplitAdapter(SplitAdapter):  # pragma: no cover - 需要图形环境
    def __init__(self) -> None:
        try:
            import tkinter as tk
            from tkinter import ttk
        except ModuleNotFoundError as exc:
            raise RuntimeError("当前环境未安装 tkinter，请改用 HeadlessSplitAdapter") from exc
        self._tk, self._ttk = tk, ttk
        self.root = tk.Tk()
        self.root.title("拼单分账页")
        self.controller = None
        self._row_widgets = []
        self._build()

    def _build(self) -> None:
        tk = self._tk
        self.body = tk.Text(self.root, width=88, height=28, state="disabled")
        self.body.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)

    def bind(self, controller) -> None:
        self.controller = controller

    def render_snapshot(self, snapshot: SplitSnapshot) -> None:
        from .app import SplitApp

        self.body.config(state="normal")
        self.body.delete("1.0", "end")
        self.body.insert("1.0", SplitApp.render_text(snapshot))
        self.body.config(state="disabled")

    def highlight_line(self, ticket_id: str, item_no: int, region: Region) -> None:
        self.root.title(
            f"拼单分账页 — 定位 {ticket_id} 第 {item_no} 行 区域 {region}"
        )

    def run(self) -> None:
        self.root.mainloop()


def is_available() -> bool:
    import importlib.util

    return importlib.util.find_spec("tkinter") is not None
