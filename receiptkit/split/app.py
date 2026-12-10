"""分账页控制器：把批识读结果、认领合分、签认与核销串成交互流程。

所有金额刷新都走纯整数运算的单一入口 refresh()，
10 人同时反复改选时只重算受影响行的份额，不做任何文本重解析，
以此保证 P95 响应在毫秒级。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..model import LineResult
from .bill import BillView, SplitLine, build_bill_view
from .gui import HeadlessSplitAdapter, SplitAdapter
from .money import format_cents
from .session import ClaimError, LockRecord, SplitSession
from .verify import VerificationReport, verify_ticket
from ..model import TicketImage


@dataclass(frozen=True)
class RowSnapshot:
    item_no: int
    text: str
    amount_cents: int
    claimed_by: tuple[str, ...]
    remaining_cents: int
    frozen: bool


@dataclass(frozen=True)
class MemberSnapshot:
    member: str
    payable_cents: int
    line_numbers: tuple[int, ...]
    locked: bool


@dataclass(frozen=True)
class SplitSnapshot:
    """一次金额刷新后的整页状态，适配器直接渲染。"""

    ticket_id: str
    rows: tuple[RowSnapshot, ...]
    members: tuple[MemberSnapshot, ...]
    paid_cents: int
    remaining_total_cents: int
    booked_total_cents: int
    locked_total_cents: int
    settled: bool


class SplitApp:
    def __init__(self, adapter: SplitAdapter | None = None) -> None:
        self.adapter = adapter or HeadlessSplitAdapter()
        self.adapter.bind(self)
        self.session: SplitSession | None = None
        self._last_snapshot: SplitSnapshot | None = None

    def load_results(self, results: list[LineResult], ticket_id: str) -> SplitSnapshot:
        """直接对接批识读（或单票识读）的解析结果。"""
        view = build_bill_view(results, ticket_id)
        self.session = SplitSession(view)
        return self.refresh()

    def load_view(self, view: BillView) -> SplitSnapshot:
        self.session = SplitSession(view)
        return self.refresh()

    def _require_session(self) -> SplitSession:
        if self.session is None:
            raise ClaimError("分账页还没有载入票据")
        return self.session

    # ---- 团员操作（与页面按钮一一对应）----

    def claim(self, item_no: int, member: str) -> SplitSnapshot:
        self._require_session().claim(item_no, member)
        return self.refresh()

    def share(self, item_no: int, members: list[str]) -> SplitSnapshot:
        self._require_session().share(item_no, members)
        return self.refresh()

    def claim_portion(self, item_no: int, member: str, cents: int) -> SplitSnapshot:
        self._require_session().claim_portion(item_no, member, cents)
        return self.refresh()

    def release(self, item_no: int, member: str) -> SplitSnapshot:
        self._require_session().release(item_no, member)
        return self.refresh()

    def confirm(self, member: str) -> LockRecord:
        record = self._require_session().confirm(member)
        self.refresh()
        return record

    def reread(self, new_results: list[LineResult]) -> SplitSnapshot:
        self._require_session().reread(new_results)
        return self.refresh()

    def verify(self, source_ticket: TicketImage, batch_results: list[LineResult]) -> VerificationReport:
        return verify_ticket(self._require_session(), source_ticket, batch_results)

    def click_line(self, item_no: int) -> SplitLine:
        """点行回原票：返回该行并通知适配器高亮物理区域。"""
        session = self._require_session()
        line = session.view.line(item_no)
        self.adapter.highlight_line(session.view.ticket_id, item_no, line.region)
        return line

    # ---- 金额刷新：唯一重算入口 ----

    def refresh(self) -> SplitSnapshot:
        session = self._require_session()
        rows = tuple(
            RowSnapshot(
                item_no=line.item_no,
                text=line.text,
                amount_cents=session.line_amount(line.item_no),
                claimed_by=tuple(sorted(session._states[line.item_no].stakes)),
                remaining_cents=session.remaining_on_line(line.item_no),
                frozen=session._states[line.item_no].frozen,
            )
            for line in session.view.lines
        )
        members = tuple(
            MemberSnapshot(
                member=name,
                payable_cents=session.payable(name),
                line_numbers=session.member_line_numbers(name),
                locked=name in session.locks,
            )
            for name in session.members()
        )
        snapshot = SplitSnapshot(
            ticket_id=session.view.ticket_id,
            rows=rows,
            members=members,
            paid_cents=session.view.paid_cents,
            remaining_total_cents=session.total_remaining(),
            booked_total_cents=session.booked_total(),
            locked_total_cents=sum(r.cents for r in session.locks.values()),
            settled=session.is_fully_settled(),
        )
        # 入账 + 待认领恒等于当前各行应付之和，任何刷新后都闭合。
        assert (
            snapshot.booked_total_cents + snapshot.remaining_total_cents
            == session.payable_total()
        )
        self._last_snapshot = snapshot
        self.adapter.render_snapshot(snapshot)
        return snapshot

    @property
    def last_snapshot(self) -> SplitSnapshot | None:
        return self._last_snapshot

    def launch(self) -> None:
        self.adapter.run()

    @staticmethod
    def render_text(snapshot: SplitSnapshot) -> str:
        lines = [f"分账页 {snapshot.ticket_id}（票面实付 {format_cents(snapshot.paid_cents)}）"]
        for row in snapshot.rows:
            owner = ",".join(row.claimed_by) if row.claimed_by else "待认领"
            lock = " [已锁]" if row.frozen else ""
            lines.append(
                f"  行{row.item_no:>2} {row.text} 应付{format_cents(row.amount_cents)} "
                f"归属={owner} 剩余{format_cents(row.remaining_cents)}{lock}"
            )
        for member in snapshot.members:
            flag = "已签认" if member.locked else "未签认"
            lines.append(
                f"  {member.member}: {format_cents(member.payable_cents)} "
                f"行{list(member.line_numbers)} [{flag}]"
            )
        lines.append(
            f"  待认领合计 {format_cents(snapshot.remaining_total_cents)}，"
            f"已入账 {format_cents(snapshot.booked_total_cents)}，"
            f"锁死 {format_cents(snapshot.locked_total_cents)}，"
            f"凑齐={snapshot.settled}"
        )
        return "\n".join(lines)
