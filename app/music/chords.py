"""音符集合 → 候選和弦（確定性核心）。

重要觀念：電吉他 solo 幾乎都是單音旋律，一個單音在許多和弦底下都成立，
所以「從 solo 推和弦」本質上是模糊的 —— 我們能做的是在一個時間窗內
收集被彈到的音，和各種和弦模板比對，輸出「排序後的候選和弦」。
這對應需求裡寫的「可能的和弦」。

若日後要得到伴奏的「實際」和弦進行，需另外混入音訊分析（hybrid），
不在本模組範圍內。
"""
from __future__ import annotations

from dataclasses import dataclass

from .tuning import NOTE_NAMES_SHARP

# 和弦模板：以半音為單位，從根音起算的音程集合。
CHORD_TEMPLATES: dict[str, tuple[int, ...]] = {
    "maj":  (0, 4, 7),
    "min":  (0, 3, 7),
    "dim":  (0, 3, 6),
    "aug":  (0, 4, 8),
    "sus2": (0, 2, 7),
    "sus4": (0, 5, 7),
    "5":    (0, 7),          # 強力和弦 power chord
    "maj7": (0, 4, 7, 11),
    "min7": (0, 3, 7, 10),
    "7":    (0, 4, 7, 10),   # 屬七
    "m7b5": (0, 3, 6, 10),
}


@dataclass(frozen=True)
class ChordCandidate:
    name: str          # 例如 "A min"、"C maj7"
    root_pc: int       # 0–11，根音的音級
    quality: str       # CHORD_TEMPLATES 的 key
    score: float       # 0–1，越高越吻合


def _pc_histogram(pitch_classes: list[int], weights: list[float] | None = None) -> dict[int, float]:
    """把音級清單累積成「音級 → 權重」直方圖。weights 預設每音記 1。"""
    if weights is None:
        weights = [1.0] * len(pitch_classes)
    hist: dict[int, float] = {}
    for pc, w in zip(pitch_classes, weights):
        hist[pc % 12] = hist.get(pc % 12, 0.0) + w
    return hist


def candidates(
    pitch_classes: list[int],
    weights: list[float] | None = None,
    *,
    top_n: int = 3,
) -> list[ChordCandidate]:
    """回傳最吻合的前 top_n 個候選和弦。

    評分邏輯：
      coverage  = 被彈的音落在和弦內音的權重比例（旋律被解釋的程度）
      presence  = 和弦內音實際出現的比例（避免硬套更大的和弦）
      score     = coverage * 0.7 + presence * 0.3
    """
    hist = _pc_histogram(pitch_classes, weights)
    total = sum(hist.values())
    if total == 0:
        return []

    played = set(hist.keys())
    results: list[ChordCandidate] = []

    for root in range(12):
        for quality, template in CHORD_TEMPLATES.items():
            chord_pcs = {(root + iv) % 12 for iv in template}

            explained = sum(w for pc, w in hist.items() if pc in chord_pcs)
            coverage = explained / total

            present = len(played & chord_pcs)
            presence = present / len(chord_pcs)

            # 和弦至少要被彈到兩個組成音才有意義（power chord 允許兩音）
            if present < min(2, len(chord_pcs)):
                continue

            score = coverage * 0.7 + presence * 0.3
            results.append(
                ChordCandidate(
                    name=f"{NOTE_NAMES_SHARP[root]} {quality}",
                    root_pc=root,
                    quality=quality,
                    score=round(score, 4),
                )
            )

    # 分數高者優先；同分時偏好組成音較少（較單純）的和弦
    results.sort(key=lambda c: (-c.score, len(CHORD_TEMPLATES[c.quality])))
    return results[:top_n]
