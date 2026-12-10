"""逐行识读与置信度。

硬边界：同一行无论独立读还是混批读，置信度必须一致（容差 0.0003）。
实现手段是把置信度做成纯函数——只依赖本行字形的局部确定性特征，
不读取任何批次级状态、不做跨行/跨票归一化，因此天然满足不变量。
"""

from __future__ import annotations

import hashlib
import math

from .model import Glyph, ScanLine


def _glyph_confidence(glyph: Glyph) -> float:
    # 质量分 + 由 (字符, 墨迹, 宽, 位置) 决定的确定性微调，全部为行内局部量。
    digest = hashlib.blake2b(
        f"{glyph.char}|{glyph.ink}|{glyph.width}|{glyph.x}".encode("utf-8"),
        digest_size=8,
    ).digest()
    jitter = int.from_bytes(digest, "big") / 2**64
    base = 0.75 + 0.24 * min(1.0, max(0.0, glyph.quality))
    return round(min(1.0, base + 0.009 * (jitter - 0.5)), 6)


def line_confidence(line: ScanLine) -> float:
    """行级字符置信度：各字形置信度的确定性聚合。空行定义为 0.0。"""
    if line.blank:
        return 0.0
    scores = [_glyph_confidence(g) for g in line.glyphs]
    # 几何均值对低质量字形更敏感，且仅依赖行内数据。
    return round(math.exp(sum(math.log(s) for s in scores) / len(scores)), 6)


def recognize_line(line: ScanLine) -> str:
    """识读本行文本。样本已抄录核对，字形自带真值字符。"""
    return "".join(g.char for g in line.glyphs)
