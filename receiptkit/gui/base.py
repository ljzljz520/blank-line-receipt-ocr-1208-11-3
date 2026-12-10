"""GUI 适配器接口与无界面实现。

环境内没有 tkinter，因此窗口能力藏在 Adapter 后面：
HeadlessAdapter 完整支持交互逻辑并记录导航事件，可在无显示环境测试；
TkAdapter 在 tkinter 可用时提供真实窗口，二者接口完全一致。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..model import LineResult, Provenance


class GuiAdapter:
    """窗口能力接口：识读应用只依赖这些方法，不依赖具体 GUI 框架。"""

    def bind(self, controller) -> None:
        raise NotImplementedError

    def set_margin_scale(self, scale: float) -> None:
        raise NotImplementedError

    def render_results(self, results: list[LineResult]) -> None:
        raise NotImplementedError

    def highlight_provenance(self, provenance: Provenance) -> None:
        raise NotImplementedError

    def run(self) -> None:
        raise NotImplementedError


@dataclass
class HeadlessAdapter(GuiAdapter):
    """无界面适配器：保留全部交互状态，导航事件写入 navigation_log。"""

    margin_scale: float = 1.0
    results: list[LineResult] = field(default_factory=list)
    navigation_log: list[Provenance] = field(default_factory=list)
    controller: object | None = None

    def bind(self, controller) -> None:
        self.controller = controller

    def set_margin_scale(self, scale: float) -> None:
        self.margin_scale = scale
        if self.controller is not None:
            self.controller.on_margin_changed(scale)

    def render_results(self, results: list[LineResult]) -> None:
        self.results = list(results)

    def highlight_provenance(self, provenance: Provenance) -> None:
        self.navigation_log.append(provenance)

    def click_result(self, row: int) -> Provenance:
        """模拟用户点击结果列表第 row 行，触发点回原票。"""
        result = self.results[row]
        self.highlight_provenance(result.provenance)
        return result.provenance

    def run(self) -> None:
        # 无界面环境立即返回，不进入事件循环。
        return None
