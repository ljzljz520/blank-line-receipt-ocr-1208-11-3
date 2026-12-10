"""分账会话：逐行认领、多人合分、签认锁定与重新识读隔离。

并发语义按“首写者得”建模：同一行同一时刻只接受第一个认领者，
重叠认领直接抛 ClaimError；被锁死的份额永久冻结，
之后即使票面重新识读，也只更新未锁行，已付分账绝不回填。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..model import LineResult
from .bill import BillView, SplitLine, build_bill_view, effective_line_amounts
from .money import equal_split


class ClaimError(RuntimeError):
    """认领/合分/签认违反状态机约束。"""


@dataclass(frozen=True)
class LockRecord:
    """团员签认后锁死的应付额（分），此后不再随任何识读变化。"""

    member: str
    cents: int
    line_numbers: tuple[int, ...]


@dataclass
class _LineState:
    item_no: int
    # 团员 -> 已出份额（分）；合分行上每人一份，独认行上只有一人占全额。
    stakes: dict[str, int] = field(default_factory=dict)
    locked_members: set[str] = field(default_factory=set)

    @property
    def frozen(self) -> bool:
        return bool(self.locked_members)


class SplitSession:
    def __init__(self, view: BillView) -> None:
        self._view = view
        self._amounts = effective_line_amounts(view)
        self._states: dict[int, _LineState] = {
            line.item_no: _LineState(line.item_no) for line in view.lines
        }
        self._locks: dict[str, LockRecord] = {}

    # ---- 只读视图 ----

    @property
    def view(self) -> BillView:
        return self._view

    def line_amount(self, item_no: int) -> int:
        return self._amounts[item_no]

    def claimed_amount(self, item_no: int) -> int:
        return sum(self._states[item_no].stakes.values())

    def remaining_on_line(self, item_no: int) -> int:
        """该行尚未分出去的剩余金额，取消认领后实时回到这里。"""
        return self._amounts[item_no] - self.claimed_amount(item_no)

    def total_remaining(self) -> int:
        """整票仍待认领的份额，随时可查。"""
        return sum(self.remaining_on_line(no) for no in self._states)

    def payable_total(self) -> int:
        """当前各行应付额之和。

        重新识读过后，冻结行保留旧价、未锁行采用新价，这个总额是
        “已入账 + 待认领”恒等式的右侧基准，而不是新票面实付。
        """
        return sum(self._amounts.values())

    def booked_total(self) -> int:
        """已分出去的份额合计（含已签认锁死与尚未签认的认领）。"""
        return sum(self.claimed_amount(no) for no in self._states)

    def members(self) -> tuple[str, ...]:
        names = set(self._locks)
        for state in self._states.values():
            names.update(state.stakes)
        return tuple(sorted(names))

    def member_line_numbers(self, member: str) -> tuple[int, ...]:
        """团员签认单上的行号集合（按行号升序）。"""
        return tuple(
            sorted(
                no
                for no, state in self._states.items()
                if member in state.stakes
            )
        )

    # ---- 认领 / 合分 ----

    def _editable(self, item_no: int) -> _LineState:
        try:
            state = self._states[item_no]
        except KeyError as exc:
            raise ClaimError(f"票据上没有第 {item_no} 行") from exc
        if state.frozen:
            raise ClaimError(f"第 {item_no} 行已签认锁死，不能再改动")
        return state

    def claim(self, item_no: int, member: str) -> None:
        """单人整行认领；已被别人占着的行拒绝重叠认领。"""
        self._require_unlocked_member(member)
        state = self._editable(item_no)
        if member in state.stakes:
            return  # 幂等：重复点自己的认领不报错
        if state.stakes:
            raise ClaimError(f"第 {item_no} 行已被 {next(iter(state.stakes))} 认领")
        state.stakes[member] = self._amounts[item_no]

    def share(self, item_no: int, members: list[str]) -> None:
        """公共开销拉几个人合分：按人均摊，1 分零头按名单顺序补。"""
        if not members or len(set(members)) != len(members):
            raise ClaimError("合分名单不能为空且不能重复")
        for member in members:
            self._require_unlocked_member(member)
        state = self._editable(item_no)
        if state.stakes:
            raise ClaimError(f"第 {item_no} 行已有人认领，不能再合分")
        parts = equal_split(self._amounts[item_no], len(members))
        state.stakes = dict(zip(members, parts))

    def claim_portion(self, item_no: int, member: str, cents: int) -> None:
        """认领取消后回流的部分剩余份额；不得超出该行剩余金额。"""
        self._require_unlocked_member(member)
        state = self._editable(item_no)
        remaining = self.remaining_on_line(item_no)
        if cents <= 0 or cents > remaining:
            raise ClaimError(f"认领份额必须在 1~{remaining} 分之间")
        state.stakes[member] = state.stakes.get(member, 0) + cents

    def release(self, item_no: int, member: str) -> None:
        """临时取消认领：份额回到行剩余金额，别人可再认领。"""
        self._require_unlocked_member(member)
        state = self._editable(item_no)
        if member not in state.stakes:
            raise ClaimError(f"{member} 没有认领第 {item_no} 行")
        del state.stakes[member]

    cancel = release

    # ---- 签认锁定 ----

    def _require_unlocked_member(self, member: str) -> None:
        if member in self._locks:
            raise ClaimError(f"{member} 已签认锁死，应付额不能再变")

    def payable(self, member: str) -> int:
        """团员当前应付额：锁死行用冻结值，其余按实时份额合计。"""
        total = 0
        for state in self._states.values():
            total += state.stakes.get(member, 0)
        return total

    def confirm(self, member: str) -> LockRecord:
        """核清后签认：锁死应付额与签认单行号。"""
        if member in self._locks:
            raise ClaimError(f"{member} 已经签认过")
        line_numbers = self.member_line_numbers(member)
        if not line_numbers:
            raise ClaimError(f"{member} 还没有认领任何行，无法签认")
        record = LockRecord(member, self.payable(member), line_numbers)
        self._locks[member] = record
        for no in line_numbers:
            self._states[no].locked_members.add(member)
        return record

    @property
    def locks(self) -> dict[str, LockRecord]:
        return dict(self._locks)

    def is_fully_settled(self) -> bool:
        """所有人分摊额度正好凑齐当前应付总额、且全部签认。

        未经历重新识读时 payable_total 即票面实付；重新识读过后
        冻结行按旧价、未锁行按新价，仍保证一分不差地凑齐。
        """
        if self.total_remaining() != 0:
            return False
        booked = sum(record.cents for record in self._locks.values())
        return booked == self.payable_total() and len(self._locks) == len(
            self.members()
        )

    # ---- 重新识读：已付分账不回填 ----

    def reread(self, new_results: list[LineResult]) -> BillView:
        """用新一轮识读结果刷新票据。

        未锁行采用新价格并重算折扣分摊；含锁死成员的行整行冻结，
        保留旧视图与旧份额，新价格一律不回填到已付分账。
        """
        new_view = build_bill_view(new_results, self._view.ticket_id)
        frozen_keys = {no for no, state in self._states.items() if state.frozen}
        old_amounts = dict(self._amounts)

        # 合并视图：冻结行保留旧 SplitLine，其余取新视图。
        merged_lines: list[SplitLine] = []
        new_numbers = {line.item_no for line in new_view.lines}
        for line in new_view.lines:
            if line.item_no in frozen_keys:
                merged_lines.append(self._view.line(line.item_no))
            else:
                merged_lines.append(line)
        for no in sorted(frozen_keys):
            if no not in new_numbers:  # 新识读漏了的冻结行也不能丢
                merged_lines.append(self._view.line(no))
        merged_lines.sort(key=lambda line: line.item_no)

        subtotal = sum(line.price_cents or 0 for line in merged_lines)
        # 折扣只在未锁行之间按新原价重新分摊；冻结行金额原样保留。
        frozen_amount = sum(old_amounts[no] for no in frozen_keys)
        fresh_paid = new_view.paid_cents - frozen_amount
        fresh_lines = [line for line in merged_lines if line.item_no not in frozen_keys]
        fresh_subtotal = sum(line.price_cents or 0 for line in fresh_lines)
        fresh_discount = max(0, fresh_subtotal - max(0, fresh_paid))

        merged = BillView(
            ticket_id=self._view.ticket_id,
            lines=tuple(merged_lines),
            subtotal_cents=subtotal,
            discount_cents=fresh_discount,
            paid_cents=new_view.paid_cents,
            footer_text=new_view.footer_text,
        )
        fresh_amounts = effective_line_amounts(
            BillView(
                ticket_id=merged.ticket_id,
                lines=tuple(fresh_lines),
                subtotal_cents=fresh_subtotal,
                discount_cents=fresh_discount,
                paid_cents=max(0, fresh_paid),
                footer_text=merged.footer_text,
            )
        )

        self._view = merged
        new_states: dict[int, _LineState] = {}
        for line in merged.lines:
            no = line.item_no
            if no in frozen_keys:
                new_states[no] = self._states[no]  # 整行冻结，份额不回填
                continue
            amount = fresh_amounts.get(no, line.price_cents or 0)
            old = self._states.get(no)
            state = _LineState(no)
            if old is not None and old.stakes:
                # 未锁行的独认者跟随新价；合分行按新额重新均摊。
                members = list(old.stakes)
                parts = (
                    equal_split(amount, len(members))
                    if len(members) > 1
                    else [amount]
                )
                state.stakes = dict(zip(members, parts))
            new_states[no] = state
        self._states = new_states
        self._amounts = {
            no: (old_amounts[no] if no in frozen_keys else fresh_amounts.get(no, 0))
            for no in self._states
        }
        return merged
