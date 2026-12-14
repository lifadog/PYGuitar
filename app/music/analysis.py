"""調性/音階偵測（Krumhansl–Schmuckler）與把位偵測。

- detect_scale：用音級直方圖與大/小調金鑰輪廓做相關，判斷根音與調式，
  回傳該音階的音級集合（供指板畫指形）。
- detect_position：由品格分佈找出主要把位（指形盒的起始品）。
"""
from __future__ import annotations

from dataclasses import dataclass

from .tuning import NOTE_NAMES_SHARP

# Krumhansl–Kessler 調性輪廓（tonic 起算）
_MAJ = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
_MIN = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
MAJOR_SCALE = (0, 2, 4, 5, 7, 9, 11)
MINOR_SCALE = (0, 2, 3, 5, 7, 8, 10)   # 自然小調


@dataclass
class ScaleInfo:
    root_pc: int
    mode: str              # "major" | "minor"
    name: str              # 例如 "A 小調自然音階"
    scale_pcs: list[int]   # 音階的音級集合
    confidence: float


def _corr(a: list[float], b: list[float]) -> float:
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    num = sum((a[i] - ma) * (b[i] - mb) for i in range(n))
    da = sum((a[i] - ma) ** 2 for i in range(n)) ** 0.5
    db = sum((b[i] - mb) ** 2 for i in range(n)) ** 0.5
    return num / (da * db) if da and db else 0.0


def detect_scale(notes) -> ScaleInfo | None:
    if not notes:
        return None
    hist = [0.0] * 12
    for n in notes:
        w = n.duration if getattr(n, "duration", 0) > 0 else 1.0
        hist[n.midi % 12] += w

    best = None  # (corr, root, mode, scale)
    for root in range(12):
        for mode, base_prof, scale in (("major", _MAJ, MAJOR_SCALE),
                                       ("minor", _MIN, MINOR_SCALE)):
            prof = [base_prof[(i - root) % 12] for i in range(12)]
            c = _corr(hist, prof)
            if best is None or c > best[0]:
                best = (c, root, mode, scale)

    c, root, mode, scale = best
    scale_pcs = [(root + iv) % 12 for iv in scale]
    name = (f"{NOTE_NAMES_SHARP[root]} 小調自然音階" if mode == "minor"
            else f"{NOTE_NAMES_SHARP[root]} 大調")
    return ScaleInfo(root_pc=root, mode=mode, name=name,
                     scale_pcs=scale_pcs, confidence=round(c, 3))


def detect_position(notes, span: int = 4) -> int:
    """回傳主要把位的起始品：含最多音的 (span+1) 品窗格之起始品。"""
    frets = [n.fret for n in notes if n.fret > 0]   # 排除空弦
    if not frets:
        return 0
    best_base, best_count = min(frets), -1
    for base in range(max(1, min(frets)), max(frets) + 1):
        cnt = sum(1 for f in frets if base <= f <= base + span)
        if cnt > best_count:
            best_count, best_base = cnt, base
    return best_base
