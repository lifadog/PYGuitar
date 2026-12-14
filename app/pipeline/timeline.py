"""音符序列 → 時間軸分段 + 每段候選和弦。

這是 MVP「和弦時間軸」的核心組裝層：把一連串帶時間戳的音符切成時間窗，
每個窗內統計音級、推出候選和弦，產出前端要畫的 JSON 結構。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from ..music import Note, candidates
from ..music.chords import ChordCandidate


@dataclass
class Segment:
    start: float
    end: float
    notes: list[str]                     # 音名清單，供顯示
    chords: list[ChordCandidate]         # 排序後的候選和弦


def build_timeline(
    notes: list[Note],
    *,
    window_sec: float = 2.0,
    top_n: int = 3,
) -> list[Segment]:
    """把音符依固定時間窗切段，逐段推候選和弦。

    window_sec 之後可改為依偵測到的小節/拍點切分（影片的黃色反白小節即為天然邊界）。
    """
    if not notes:
        return []

    notes = sorted(notes, key=lambda n: n.start)
    t_end = max(n.start + n.duration for n in notes)

    segments: list[Segment] = []
    t = 0.0
    while t < t_end:
        w_start, w_end = t, t + window_sec
        in_window = [n for n in notes if w_start <= n.start < w_end]
        if in_window:
            pcs = [n.midi % 12 for n in in_window]
            # 以持續時間當權重；若無時值資訊（duration=0）則每音等權
            weights = [n.duration if n.duration > 0 else 1.0 for n in in_window]
            segments.append(
                Segment(
                    start=round(w_start, 3),
                    end=round(w_end, 3),
                    notes=[n.name for n in in_window],
                    chords=candidates(pcs, weights, top_n=top_n),
                )
            )
        t = w_end
    return segments


def timeline_to_dict(segments: list[Segment]) -> list[dict]:
    """轉成可直接 JSON 序列化的結構（給 FastAPI 回傳用）。"""
    out = []
    for seg in segments:
        d = asdict(seg)
        d["chords"] = [asdict(c) for c in seg.chords]
        out.append(d)
    return out
