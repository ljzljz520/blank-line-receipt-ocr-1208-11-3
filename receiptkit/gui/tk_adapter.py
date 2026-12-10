"""tkinter 窗口适配器：仅在运行环境装了 tkinter 时才导入。"""

from __future__ import annotations

from ..model import LineResult, Provenance
from .base import GuiAdapter


class TkAdapter(GuiAdapter):
    def __init__(self) -> None:
        try:
            import tkinter as tk
            from tkinter import ttk
        except ModuleNotFoundError as exc:  # pragma: no cover - 取决于运行环境
            raise RuntimeError("当前环境未安装 tkinter，请改用 HeadlessAdapter") from exc
        self._tk = tk
        self._ttk = ttk
        self.root = tk.Tk()
        self.root.title("小票批量识读窗口")
        self.controller = None
        self._row_widgets: list[tuple[object, LineResult]] = []
        self._build()

    def _build(self) -> None:
        tk, ttk = self._tk, self._ttk
        top = ttk.Frame(self.root, padding=8)
        top.grid(row=0, column=0, sticky="ew")
        ttk.Label(top, text="空白边距").grid(row=0, column=0)
        self.scale_var = tk.DoubleVar(value=1.0)
        scale = ttk.Scale(top, from_=0.5, to=2.0, variable=self.scale_var,
                          command=lambda _v: self._on_scale())
        scale.grid(row=0, column=1, sticky="ew", padx=8)
        self.scale_label = ttk.Label(top, text="1.00x")
        self.scale_label.grid(row=0, column=2)
        ttk.Button(top, text="插入短票", command=self._insert_short).grid(row=0, column=3, padx=8)
        ttk.Button(top, text="开始跑批", command=self._run_batch).grid(row=0, column=4)

        self.list_frame = ttk.Frame(self.root, padding=8)
        self.list_frame.grid(row=1, column=0, sticky="nsew")
        self.canvas = tk.Canvas(self.list_frame, width=640, height=480, bg="white")
        self.canvas.grid(row=0, column=0, sticky="nsew")

    def bind(self, controller) -> None:
        self.controller = controller

    def _on_scale(self) -> None:
        scale = round(float(self.scale_var.get()), 3)
        self.scale_label.config(text=f"{scale:.2f}x")
        self.controller.on_margin_changed(scale)

    def _insert_short(self) -> None:
        self.controller.on_insert_short()

    def _run_batch(self) -> None:
        self.controller.on_run_batch()

    def set_margin_scale(self, scale: float) -> None:
        self.scale_var.set(scale)

    def render_results(self, results: list[LineResult]) -> None:
        for widget, _ in self._row_widgets:
            widget.destroy()
        self._row_widgets.clear()
        for row, result in enumerate(results):
            label = (f"[{result.item_no}]" if result.item_no is not None else "[空行]")
            text = f"{result.ticket_id} {label} {result.text}  conf={result.confidence:.4f}"
            widget = self._ttk.Label(self.canvas, text=text, cursor="hand2")
            widget.grid(row=row, column=0, sticky="w")
            widget.bind("<Button-1>", lambda _e, r=result: self.controller.on_result_clicked(r))
            self._row_widgets.append((widget, result))

    def highlight_provenance(self, provenance: Provenance) -> None:
        self.root.title(
            f"小票批量识读窗口 — 定位 {provenance.ticket_id} 第 {provenance.line_index} 行 "
            f"区域 {provenance.region}"
        )

    def run(self) -> None:  # pragma: no cover - 需要图形环境
        self.root.mainloop()


def is_available() -> bool:
    import importlib.util

    return importlib.util.find_spec("tkinter") is not None
