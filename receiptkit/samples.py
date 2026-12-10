"""40 张抄录核对样本的确定性生成器。

样本带真值文本与真实商品行标记，供 8 轮打乱重排回归使用。
生成结果只依赖种子，重复运行逐字节一致。
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from .model import Glyph, ScanLine, TicketImage

_PRODUCTS = (
    "瓶装矿泉水", "全麦面包", "纯牛奶 1L", "自由放养鸡蛋", "东北大米 5kg",
    "冷萃咖啡", "原味酸奶", "香蕉一把", "三文鱼刺身", "有机西兰花",
    "酱油 500ml", "挂面三连包", "脐橙四斤", "黑巧克力", "玉米油 2L",
    "抽纸六包装", "洗洁精", "冷冻饺子", "即食燕麦", "苏打饼干",
    "豆腐一盒", "猪里脊", "现烤鸡腿", "气泡水六罐", "花生酱",
    "蓝莓盒装", "红富士苹果", "手冲咖啡豆", "低盐火腿", "陈醋",
    "番茄一斤", "土豆两斤", "生菜一棵", "全麦贝果", "奶油草莓",
    "椰汁四罐", "冷藏黄油", "鲜虾 300g", "挂面调料包", "厨房湿巾",
)


@dataclass(frozen=True)
class Sample:
    ticket: TicketImage
    expected_items: tuple[str, ...]  # 仅真实商品行的真值文本（连续序号对应）


def _glyphs_for(text: str, rng: random.Random, line_top: int) -> tuple[Glyph, ...]:
    glyphs = []
    x = 8
    for ch in text:
        width = rng.randint(10, 18)
        glyphs.append(
            Glyph(
                char=ch,
                quality=round(rng.uniform(0.55, 1.0), 4),
                ink=rng.randint(40, 220),
                x=x,
                width=width,
            )
        )
        x += width + rng.randint(1, 3)
    return tuple(glyphs)


def build_samples(seed: int = 20261210) -> tuple[Sample, ...]:
    rng = random.Random(seed)
    samples: list[Sample] = []
    for i in range(40):
        ticket_id = f"R{i:03d}"
        # 前 6 张是只有 2~4 个商品的短票，便于做插队测试。
        item_count = rng.randint(2, 4) if i < 6 else rng.randint(8, 26)
        lines: list[ScanLine] = []
        expected: list[str] = []
        top = 0
        line_h = 24
        # 票头后固定夹一条空行，商品区中间再按概率夹空行，尾部也可能夹。
        lines.append(ScanLine(0, _glyphs_for(f"收据 {ticket_id}", rng, top), top, line_h))
        top += line_h
        lines.append(ScanLine(len(lines), (), top, line_h))
        top += line_h
        for j in range(item_count):
            if j > 0 and rng.random() < 0.22:
                lines.append(ScanLine(len(lines), (), top, line_h))  # 夹在中间的空行
                top += line_h
            text = f"{j + 1:02d} {_PRODUCTS[(i * 7 + j) % len(_PRODUCTS)]} x1"
            lines.append(ScanLine(len(lines), _glyphs_for(text, rng, top), top, line_h, is_item=True))
            expected.append(text)
            top += line_h
        if rng.random() < 0.5:
            lines.append(ScanLine(len(lines), (), top, line_h))
            top += line_h
        lines.append(ScanLine(len(lines), _glyphs_for("合计 谢谢惠顾", rng, top), top, line_h))
        ticket = TicketImage(
            ticket_id=ticket_id,
            lines=tuple(lines),
            margin_top=rng.randint(20, 60),
            margin_bottom=rng.randint(20, 60),
            margin_left=rng.randint(12, 40),
            margin_right=rng.randint(12, 40),
            width=360,
        )
        samples.append(Sample(ticket, tuple(expected)))
    return tuple(samples)
