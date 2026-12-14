"""弦/品 → 音高 映射（確定性核心）。

吉他 tab 以「第幾弦、第幾品」記錄音符，只要給定調弦，音高就是唯一確定的，
不含任何機率或猜測。這一層是整條 pipeline 最穩的地基，CV 辨識出
(弦, 品) 之後就交給這裡轉成音高。
"""
from __future__ import annotations

from dataclasses import dataclass

# 音名（以 MIDI note number 對 12 取餘數查表）。預設以升記號表示。
NOTE_NAMES_SHARP = [
    "C", "C#", "D", "D#", "E", "F",
    "F#", "G", "G#", "A", "A#", "B",
]

# 常見調弦：key 為調弦名稱，value 為「第1弦(最細) → 第6弦(最粗)」的空弦 MIDI。
# 標準調弦 EADGBE：高音 E4=64, B3=59, G3=55, D3=50, A2=45, 低音 E2=40
TUNINGS: dict[str, tuple[int, int, int, int, int, int]] = {
    "standard":    (64, 59, 55, 50, 45, 40),
    "drop_d":      (64, 59, 55, 50, 45, 38),   # 第6弦降全音到 D2
    "eb_standard": (63, 58, 54, 49, 44, 39),   # 整體降半音
}


@dataclass(frozen=True)
class Note:
    """一個被彈奏的音符。string/fret 來自 CV，midi/name 由本模組推導。"""
    string: int            # 1=最細(高音 E) … 6=最粗(低音 E)
    fret: int              # 0=空弦
    midi: int
    name: str              # 例如 "A4"
    start: float = 0.0     # 起始秒數（時間軸對齊用）
    duration: float = 0.0  # 持續秒數；OCR 初期可能為 0


def fret_to_midi(string: int, fret: int, tuning: str = "standard") -> int:
    """(弦, 品) → MIDI note number。"""
    if tuning not in TUNINGS:
        raise ValueError(f"未知調弦：{tuning}")
    if not 1 <= string <= 6:
        raise ValueError(f"弦號必須是 1–6，收到 {string}")
    if fret < 0:
        raise ValueError(f"品格不可為負：{fret}")
    return TUNINGS[tuning][string - 1] + fret


def midi_to_name(midi: int) -> str:
    """MIDI → 科學音高記號法音名（MIDI 60 = C4）。"""
    name = NOTE_NAMES_SHARP[midi % 12]
    octave = midi // 12 - 1
    return f"{name}{octave}"


def make_note(
    string: int,
    fret: int,
    *,
    start: float = 0.0,
    duration: float = 0.0,
    tuning: str = "standard",
) -> Note:
    """由 CV 結果組出一個完整的 Note。"""
    midi = fret_to_midi(string, fret, tuning)
    return Note(
        string=string,
        fret=fret,
        midi=midi,
        name=midi_to_name(midi),
        start=start,
        duration=duration,
    )
