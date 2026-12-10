"""拼单合购分账：直接消费批识读结果，支持逐行认领、合分、签认锁定与核销。"""

from .money import parse_amount_cents, format_cents, allocate_largest_remainder, equal_split
from .bill import BillView, SplitLine, build_bill_view, effective_line_amounts
from .session import ClaimError, LockRecord, SplitSession
from .verify import (
    LineLocation,
    VerificationReport,
    verify_ticket,
    find_duplicate_numbers,
    suggest_owner,
    reconcile_paid_total,
    describe_report,
)
from .app import SplitApp, SplitSnapshot, RowSnapshot, MemberSnapshot
from .gui import SplitAdapter, HeadlessSplitAdapter
from .fixtures import (
    build_priced_ticket,
    build_short_ticket,
    build_complex_bills,
)

__all__ = [
    "parse_amount_cents",
    "format_cents",
    "allocate_largest_remainder",
    "equal_split",
    "BillView",
    "SplitLine",
    "build_bill_view",
    "effective_line_amounts",
    "ClaimError",
    "LockRecord",
    "SplitSession",
    "LineLocation",
    "VerificationReport",
    "verify_ticket",
    "find_duplicate_numbers",
    "suggest_owner",
    "reconcile_paid_total",
    "describe_report",
    "SplitApp",
    "SplitSnapshot",
    "RowSnapshot",
    "MemberSnapshot",
    "SplitAdapter",
    "HeadlessSplitAdapter",
    "build_priced_ticket",
    "build_short_ticket",
    "build_complex_bills",
]
