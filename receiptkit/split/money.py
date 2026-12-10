"""分账金额工具：金额一律用整数“分”存储，杜绝浮点零头误差。

整单折扣按各行原价占比分摊到行（最大余数法），保证分摊额之和
与折扣总额一分不差；多人合分同一行时同样用最大余数法切分，
使各人份额之和严格等于该行应付额。
"""

from __future__ import annotations

import re

# 行内价格形如 ¥12.30，允许被截断成 ¥12.3 或 ¥12（票面半截场景）。
_PRICE_RE = re.compile(r"¥\s*(-?\d+)(?:\.(\d{1,2}))?")


def parse_amount_cents(text: str) -> int | None:
    """解析文本中最后一个 ¥ 金额；没有可识读金额时返回 None。"""
    matches = list(_PRICE_RE.finditer(text))
    if not matches:
        return None
    match = matches[-1]
    yuan = int(match.group(1))
    frac_text = match.group(2)
    if frac_text is None:
        frac = 0
    elif len(frac_text) == 1:
        frac = int(frac_text) * 10  # 被截断的一位小数按角处理
    else:
        frac = int(frac_text)
    cents = abs(yuan) * 100 + frac
    return -cents if yuan < 0 else cents


def format_cents(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    return f"{sign}¥{abs(cents) // 100}.{abs(cents) % 100:02d}"


def allocate_largest_remainder(total: int, weights: list[int]) -> list[int]:
    """按权重把 total 分切成与 weights 等长的整数份，份额之和严格等于 total。

    先按比例取整份，再把因取整产生的零头按余数从大到小补 1 分；
    权重全为零时均摊（零头按位置补，保证确定性）。
    """
    n = len(weights)
    if n == 0:
        return []
    if total < 0:
        return [-part for part in allocate_largest_remainder(-total, weights)]
    weight_sum = sum(weights)
    if weight_sum == 0:
        base, rem = divmod(total, n)
        return [base + (1 if i < rem else 0) for i in range(n)]

    raw = [total * w / weight_sum for w in weights]
    floors = [int(x) for x in raw]
    remainder = total - sum(floors)
    order = sorted(range(n), key=lambda i: (raw[i] - floors[i], -i), reverse=True)
    shares = list(floors)
    for k in range(remainder):
        shares[order[k]] += 1
    assert sum(shares) == total
    return shares


def equal_split(total: int, people: int) -> list[int]:
    """无权重均摊：拆不开的 1 分钱零头按团员顺序补给前几人。"""
    if people <= 0:
        raise ValueError("合分人数必须为正数")
    return allocate_largest_remainder(total, [1] * people)
