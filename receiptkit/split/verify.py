"""人工核销：拿票据原件核对实际入账、待认领份额与行图位置。

核销报告直接对照 run_standalone 的单票识读结果——那是同票版基准：
- 故意漏行：基准里有、分账视图里没有的商品号；
- 错误去重：基准商品号唯一却在混批流里出现多份不一致内容，或被并成一行；
- 参考归属：未认领行按确定性规则推荐团员，同票同状态重复运行结果不变。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..model import LineResult, Region
from ..pipeline import run_standalone
from ..model import TicketImage
from .bill import BillView
from .money import format_cents
from .session import SplitSession


@dataclass(frozen=True)
class LineLocation:
    """人工核销票据上的一条行图定位：行号 + 物理区域 + 文本与金额。"""

    item_no: int
    line_index: int
    region: Region
    text: str
    amount_cents: int
    claimed_by: tuple[str, ...]
    remaining_cents: int


@dataclass(frozen=True)
class VerificationReport:
    ticket_id: str
    locations: tuple[LineLocation, ...]
    booked_cents: int          # 实际入账：全部已认领份额（含锁死）
    locked_cents: int          # 已签认锁死的应付额
    pending_cents: int         # 仍待认领的份额
    omitted_numbers: tuple[int, ...]   # 对照单票基准查出的漏行
    duplicate_numbers: tuple[int, ...]  # 错误去重/重复识读的商品号
    suggestions: dict[int, str]        # 未认领行的参考归属团员

    @property
    def booked_plus_pending(self) -> int:
        """已入账 + 待认领 = 当前各行应付之和（重新识读后仍闭合）。"""
        return self.booked_cents + self.pending_cents


def find_duplicate_numbers(results: list[LineResult], ticket_id: str) -> tuple[int, ...]:
    """混批流中同一商品号出现多份且内容不一致，即错误去重。"""
    texts: dict[int, set[str]] = {}
    for result in results:
        if result.ticket_id != ticket_id or not result.is_item_line:
            continue
        assert result.item_no is not None
        texts.setdefault(result.item_no, set()).add(result.text)
    return tuple(sorted(no for no, variants in texts.items() if len(variants) > 1))


def suggest_owner(session: SplitSession, item_no: int) -> str | None:
    """未认领行的参考归属（确定性）：

    1. 与该行商品同名的其他行已被谁认领，优先推荐同一人；
    2. 否则推荐当前应付额最少的团员，避免分账进一步倾斜；
    3. 票上还没有任何团员时返回 None。
    """
    view = session.view
    target = view.line(item_no)
    product = _product_name(target.text)
    owners: dict[str, int] = {}
    for line in view.lines:
        if line.item_no == item_no:
            continue
        state = session._states.get(line.item_no)
        if state and _product_name(line.text) == product:
            for member in state.stakes:
                owners[member] = owners.get(member, 0) + 1
    if owners:
        return sorted(owners.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]

    members = session.members()
    if not members:
        return None
    return sorted(members, key=lambda m: (session.payable(m), m))[0]


def _product_name(text: str) -> str:
    """剥掉行号与 ¥ 金额，只留商品名用于同名推荐。"""
    head, _, _ = text.partition("¥")
    return head.strip()


def verify_ticket(
    session: SplitSession,
    source_ticket: TicketImage,
    batch_results: list[LineResult],
) -> VerificationReport:
    """对一张票出人工核销报告。"""
    view = session.view
    baseline = [r for r in run_standalone(source_ticket) if r.is_item_line]
    baseline_numbers = {r.item_no for r in baseline}
    view_numbers = {line.item_no for line in view.lines}
    omitted = tuple(sorted(baseline_numbers - view_numbers))
    duplicates = find_duplicate_numbers(batch_results, view.ticket_id)

    locations: list[LineLocation] = []
    suggestions: dict[int, str] = {}
    for line in view.lines:
        state = session._states[line.item_no]
        remaining = session.remaining_on_line(line.item_no)
        locations.append(
            LineLocation(
                item_no=line.item_no,
                line_index=line.line_index,
                region=line.region,
                text=line.text,
                amount_cents=session.line_amount(line.item_no),
                claimed_by=tuple(sorted(state.stakes)),
                remaining_cents=remaining,
            )
        )
        if remaining > 0:
            owner = suggest_owner(session, line.item_no)
            if owner is not None:
                suggestions[line.item_no] = owner

    booked = session.booked_total()
    locked = sum(record.cents for record in session.locks.values())
    return VerificationReport(
        ticket_id=view.ticket_id,
        locations=tuple(locations),
        booked_cents=booked,
        locked_cents=locked,
        pending_cents=session.total_remaining(),
        omitted_numbers=omitted,
        duplicate_numbers=duplicates,
        suggestions=suggestions,
    )


def reconcile_paid_total(session: SplitSession) -> bool:
    """所有人分摊额度之和必须正好凑齐应付总额，一分不差。

    未重新识读时该总额就是票面实付；重新识读过后冻结行保留旧价，
    应付总额为各行当前应付之和，入账 + 待认领与之严格相等。
    """
    booked = sum(record.cents for record in session.locks.values())
    return (
        session.total_remaining() == 0
        and booked == session.payable_total()
    )


def describe_report(report: VerificationReport) -> str:
    """便于人工核销阅读的文本视图。"""
    lines = [
        f"票据 {report.ticket_id} 核销：",
        f"  实际入账 {format_cents(report.booked_cents)}"
        f"（锁死 {format_cents(report.locked_cents)}），"
        f"待认领 {format_cents(report.pending_cents)}",
    ]
    for loc in report.locations:
        owner = ",".join(loc.claimed_by) if loc.claimed_by else "未认领"
        lines.append(
            f"  行{loc.item_no:>2} (物理行{loc.line_index:>2}) "
            f"区域({loc.region.top},{loc.region.left}) {loc.text} "
            f"应付={format_cents(loc.amount_cents)} 归属={owner} "
            f"剩余={format_cents(loc.remaining_cents)}"
        )
    if report.omitted_numbers:
        lines.append(f"  疑似漏行: {list(report.omitted_numbers)}")
    if report.duplicate_numbers:
        lines.append(f"  疑似错误去重: {list(report.duplicate_numbers)}")
    if report.suggestions:
        lines.append(
            "  参考归属: "
            + ", ".join(f"行{k}->{v}" for k, v in sorted(report.suggestions.items()))
        )
    return "\n".join(lines)
