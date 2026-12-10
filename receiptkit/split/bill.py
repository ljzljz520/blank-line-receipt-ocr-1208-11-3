"""把批识读的 LineResult 流组装成可分账的票据视图。

只消费识读结果（不重跑 OCR）：商品行按 (票号, 商品号) 建索引，
商品号与单票独立识读完全同源，因此分账签认单行号就是
run_standalone 给出的行号。空行、票头票尾被自然排除。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..model import LineResult, Region
from .money import parse_amount_cents


@dataclass(frozen=True)
class SplitLine:
    """一条可认领的商品行；price_cents 为 None 表示金额被截断、待重新识读。"""

    ticket_id: str
    item_no: int
    text: str
    confidence: float
    price_cents: int | None
    region: Region
    line_index: int  # 票面物理行号，供人工核销点回行图位置

    @property
    def key(self) -> tuple[str, int]:
        return (self.ticket_id, self.item_no)


@dataclass(frozen=True)
class BillView:
    """一张票的分账视图：行原价之和、整单折扣与票面实付（均为分）。"""

    ticket_id: str
    lines: tuple[SplitLine, ...]
    subtotal_cents: int
    discount_cents: int
    paid_cents: int
    footer_text: str

    def line(self, item_no: int) -> SplitLine:
        for line in self.lines:
            if line.item_no == item_no:
                return line
        raise KeyError(item_no)


def _paid_and_discount(footer_lines: list[LineResult]) -> tuple[int, int, str]:
    """从票尾行提取折扣与实付；实付以最后一个 ¥ 金额为准。"""
    discount = 0
    paid: int | None = None
    footer_text = ""
    for result in footer_lines:
        footer_text = result.text
        if "折扣" in result.text or "优惠" in result.text:
            amount = parse_amount_cents(result.text)
            if amount is not None:
                discount = amount
        else:
            amount = parse_amount_cents(result.text)
            if amount is not None:
                paid = amount
    return (paid if paid is not None else 0), discount, footer_text


def build_bill_view(results: list[LineResult], ticket_id: str) -> BillView:
    """从一批识读结果中挑出指定票的行，组装分账视图。

    混批里同一张票可能被劈成两段，按商品号归并即可恢复全票；
    若流里出现重复入队导致同一商品号出现两份且内容不一致，
    视为错误去重，直接拒绝并由核销层报告。
    """
    mine = [r for r in results if r.ticket_id == ticket_id]
    if not mine:
        raise KeyError(f"识读结果中找不到票据 {ticket_id}")

    lines: list[SplitLine] = []
    seen: dict[int, LineResult] = {}
    footer: list[LineResult] = []
    for result in mine:
        if result.is_item_line:
            assert result.item_no is not None
            if result.item_no in seen and seen[result.item_no].text != result.text:
                raise ValueError(
                    f"商品号 {result.item_no} 出现两份不一致内容，疑似错误去重"
                )
            seen.setdefault(result.item_no, result)
        elif not result.is_blank:
            footer.append(result)

    for result in sorted(seen.values(), key=lambda r: r.item_no):
        lines.append(
            SplitLine(
                ticket_id=ticket_id,
                item_no=result.item_no,  # type: ignore[arg-type]
                text=result.text,
                confidence=result.confidence,
                price_cents=parse_amount_cents(result.text),
                region=result.provenance.region,
                line_index=result.provenance.line_index,
            )
        )

    subtotal = sum(line.price_cents or 0 for line in lines)
    paid, discount, footer_text = _paid_and_discount(footer)
    # 票面实付是权威值；折扣行缺失或对不上时由实付反推，保证二者自洽。
    if subtotal - discount != paid:
        discount = max(0, subtotal - paid)
    return BillView(
        ticket_id=ticket_id,
        lines=tuple(lines),
        subtotal_cents=subtotal,
        discount_cents=discount,
        paid_cents=paid,
        footer_text=footer_text,
    )


def effective_line_amounts(view: BillView) -> dict[int, int]:
    """整单折扣按各行原价占比分摊后的行应付额（最大余数法，分毫不差）。"""
    from .money import allocate_largest_remainder

    prices = {line.item_no: line.price_cents or 0 for line in view.lines}
    if view.discount_cents == 0 or not prices:
        return dict(prices)
    discounted = allocate_largest_remainder(
        view.subtotal_cents - view.discount_cents, list(prices.values())
    )
    return dict(zip(prices.keys(), discounted))
