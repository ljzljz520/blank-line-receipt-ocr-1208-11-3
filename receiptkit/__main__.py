"""程序入口：有 tkinter 开窗，否则使用无界面适配器跑通完整流程。"""

from __future__ import annotations

from .app import BatchReceiptApp
from .samples import build_samples


def main() -> None:
    samples = build_samples()
    adapter = None
    try:
        from .gui.tk_adapter import TkAdapter, is_available

        if is_available():
            adapter = TkAdapter()
            print("已打开 tkinter 识读窗口")
    except RuntimeError:
        adapter = None

    app = BatchReceiptApp(adapter)
    app.load_tickets([s.ticket for s in samples])
    if adapter is None:
        results = app.on_run_batch()
        print(f"当前环境无 tkinter，以无界面模式跑通：共 {len(results)} 行，"
              f"商品行 {sum(1 for r in results if not r.is_blank)} 条")
    app.launch()


if __name__ == "__main__":
    main()
