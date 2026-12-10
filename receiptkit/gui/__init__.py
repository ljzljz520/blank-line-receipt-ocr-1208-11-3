"""GUI 包：默认导出无界面适配器，Tk 适配器按需导入。"""

from .base import GuiAdapter, HeadlessAdapter

__all__ = ["GuiAdapter", "HeadlessAdapter"]
