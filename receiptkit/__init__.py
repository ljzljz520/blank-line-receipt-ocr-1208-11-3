"""小票批量识读：纯标准库核心引擎 + 可替换 GUI 适配器。"""

from .model import Glyph, LineResult, Provenance, Region, ScanLine, TicketImage
from .margin import MarginView
from .recognize import recognize_line, line_confidence
from .queue import BatchQueue, Segment
from .pipeline import run_batch, run_standalone
from .split import (
    BillView,
    ClaimError,
    HeadlessSplitAdapter,
    LockRecord,
    SplitApp,
    SplitSession,
    VerificationReport,
    build_bill_view,
    build_complex_bills,
    build_priced_ticket,
    build_short_ticket,
    verify_ticket,
)

__all__ = [
    "Glyph",
    "LineResult",
    "Provenance",
    "Region",
    "ScanLine",
    "TicketImage",
    "MarginView",
    "recognize_line",
    "line_confidence",
    "BatchQueue",
    "Segment",
    "run_batch",
    "run_standalone",
    "BillView",
    "ClaimError",
    "HeadlessSplitAdapter",
    "LockRecord",
    "SplitApp",
    "SplitSession",
    "VerificationReport",
    "build_bill_view",
    "build_complex_bills",
    "build_priced_ticket",
    "build_short_ticket",
    "verify_ticket",
]
