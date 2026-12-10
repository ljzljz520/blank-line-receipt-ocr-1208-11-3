"""分账场景的确定性样本：带 ¥ 金额的商品行、整单折扣与截断行。

与识读样本同构（票头 + 空行 + 商品行 + 空行 + 票尾），
商品行文本尾部带 ¥ 价格，票尾带折扣行与实付行；
一切只依赖种子，重复运行逐字节一致。
"""

from __future__ import annotations

import random

from ..model import Glyph, ScanLine, TicketImage

_PRODUCTS = (
    "瓶装矿泉水", "全麦面包", "纯牛奶", "放养鸡蛋", "东北大米",
    "冷萃咖啡", "原味酸奶", "香蕉", "三文鱼", "有机西兰花",
    "酱油", "挂面三连包", "脐橙", "黑巧克力", "玉米油",
    "抽纸六包", "洗洁精", "冷冻饺子", "即食燕麦", "苏打饼干",
)


def _glyphs_for(text: str, rng: random.Random) -> tuple[Glyph, ...]:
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


def _price_text(cents: int, truncate: bool = False) -> str:
    if truncate:
        # 被裁掉半截：只剩元，角分丢失。
        return f"¥{cents // 100}"
    return f"¥{cents // 100}.{cents % 100:02d}"


def build_priced_ticket(
    ticket_id: str,
    item_prices: list[int],
    *,
    discount_cents: int = 0,
    seed: int = 0,
    truncated_item: int | None = None,
    blank_every: int = 3,
) -> TicketImage:
    """构造一张带金额的票。

    item_prices 为各行原价（分）；discount_cents 为整单折扣；
    truncated_item 指定被截断、价格读不全的商品号（1 起）。
    """
    rng = random.Random(seed or hash(ticket_id) & 0xFFFF)
    lines: list[ScanLine] = []
    top = 0
    line_h = 24

    lines.append(ScanLine(len(lines), _glyphs_for(f"收据 {ticket_id}", rng), top, line_h))
    top += line_h
    lines.append(ScanLine(len(lines), (), top, line_h))
    top += line_h

    for idx, price in enumerate(item_prices, start=1):
        if idx > 1 and idx % blank_every == 0:
            lines.append(ScanLine(len(lines), (), top, line_h))
            top += line_h
        price_token = _price_text(
            price, truncate=(truncated_item == idx)
        )
        text = f"{idx:02d} {_PRODUCTS[(seed + idx) % len(_PRODUCTS)]} {price_token}"
        lines.append(
            ScanLine(len(lines), _glyphs_for(text, rng), top, line_h, is_item=True)
        )
        top += line_h

    lines.append(ScanLine(len(lines), (), top, line_h))
    top += line_h
    subtotal = sum(item_prices)
    paid = subtotal - discount_cents
    if discount_cents:
        discount_text = f"整单折扣 -¥{discount_cents // 100}.{discount_cents % 100:02d}"
        lines.append(ScanLine(len(lines), _glyphs_for(discount_text, rng), top, line_h))
        top += line_h
    paid_text = f"实付 ¥{paid // 100}.{paid % 100:02d} 谢谢惠顾"
    lines.append(ScanLine(len(lines), _glyphs_for(paid_text, rng), top, line_h))

    return TicketImage(
        ticket_id=ticket_id,
        lines=tuple(lines),
        margin_top=rng.randint(20, 60),
        margin_bottom=rng.randint(20, 60),
        margin_left=rng.randint(12, 40),
        margin_right=rng.randint(12, 40),
        width=360,
    )


def build_short_ticket(ticket_id: str, *, seed: int = 1) -> TicketImage:
    """单行短票：只有一个商品行，用于混批交叉。"""
    rng = random.Random(seed)
    return build_priced_ticket(
        ticket_id, [rng.randint(300, 2500)], seed=seed, blank_every=99
    )


def build_complex_bills(count: int = 90, *, seed: int = 20261210) -> list[TicketImage]:
    """90 笔含整单折扣、且常拆不开 1 分钱零头的复杂账单。"""
    rng = random.Random(seed)
    bills: list[TicketImage] = []
    for i in range(count):
        n_items = rng.randint(5, 18)
        prices = [rng.randint(199, 8999) for _ in range(n_items)]
        subtotal = sum(prices)
        # 折扣率 1%~12%，刻意制造大量除不尽、带 1 分零头的实付。
        discount = subtotal * rng.randint(1, 12) // 100
        bills.append(
            build_priced_ticket(
                f"C{i:03d}", prices, discount_cents=discount, seed=seed + i
            )
        )
    return bills
