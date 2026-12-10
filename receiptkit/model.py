"""核心数据模型。

票面用“光栅行”表示：每张票是若干 ScanLine，每行带若干 Glyph。
空行是 zero glyph 的 ScanLine，真实商品行至少有一个 Glyph。
模型刻意不持有任何可膨胀的像素缓冲——边距只是坐标元数据，
翻倍边距不会产生第二份光栅，这是 RSS 上限的结构性保证。
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Glyph:
    """单个字形：识别文本 + 与批处理上下文无关的局部质量特征。"""

    char: str
    quality: float  # 0.0~1.0，字形自身的成像质量
    ink: int  # 墨迹像素数
    x: int  # 票面内横坐标
    width: int


@dataclass(frozen=True)
class Region:
    """票面物理区域坐标，供 GUI 点回原票定位。"""

    top: int
    bottom: int
    left: int
    right: int


@dataclass(frozen=True)
class ScanLine:
    """一条物理扫描行；glyphs 为空即空行，is_item 标记是否为真实商品行。"""

    index: int
    glyphs: tuple[Glyph, ...]
    top: int
    height: int
    is_item: bool = False
    blank: bool = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "blank", len(self.glyphs) == 0)

    @property
    def region(self) -> Region:
        left = min((g.x for g in self.glyphs), default=0)
        right = max((g.x + g.width for g in self.glyphs), default=0)
        return Region(self.top, self.top + self.height, left, right)


@dataclass(frozen=True)
class TicketImage:
    """一张票的不可变票面：逻辑行 + 原始边距元数据（无像素拷贝）。"""

    ticket_id: str
    lines: tuple[ScanLine, ...]
    margin_top: int
    margin_bottom: int
    margin_left: int
    margin_right: int
    width: int

    @property
    def item_lines(self) -> tuple[ScanLine, ...]:
        return tuple(line for line in self.lines if not line.blank)


@dataclass(frozen=True)
class Provenance:
    """逐行溯源：结果行 -> 原票 ID + 物理行号 + 区域。"""

    ticket_id: str
    line_index: int
    region: Region


@dataclass(frozen=True)
class LineResult:
    """识读结果的一行。空行 item_no 为 None，且不进入商品列表。"""

    ticket_id: str
    item_no: int | None
    text: str
    confidence: float
    provenance: Provenance

    @property
    def is_blank(self) -> bool:
        return self.text == ""

    @property
    def is_item_line(self) -> bool:
        """是否为带连续商品号的真实商品行。"""
        return self.item_no is not None
