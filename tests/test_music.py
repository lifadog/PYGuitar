"""樂理核心自我驗證。可直接執行：python -m tests.test_music

不依賴 pytest，用純 assert + 列印，方便你快速確認邏輯正確。
"""
from __future__ import annotations

from app.music import make_note, fret_to_midi, midi_to_name, candidates
from app.pipeline import build_timeline, timeline_to_dict


def test_tuning():
    # 空弦音高（標準調弦）
    assert midi_to_name(fret_to_midi(1, 0)) == "E4"   # 第1弦空弦 = 高音 E4
    assert midi_to_name(fret_to_midi(6, 0)) == "E2"   # 第6弦空弦 = 低音 E2
    assert midi_to_name(fret_to_midi(5, 0)) == "A2"
    # 第5弦第3品 = C3
    assert midi_to_name(fret_to_midi(5, 3)) == "C3"
    print("[OK] tuning：弦品轉音高正確")


def test_chords():
    # C E G → 應以 C maj 為首
    c_major = candidates([0, 4, 7])
    assert c_major[0].name == "C maj", c_major
    # A C E → 應以 A min 為首
    a_minor = candidates([9, 0, 4])
    assert a_minor[0].name == "A min", a_minor
    # 強力和弦 E5：E B
    e5 = candidates([4, 11])
    assert any(c.name == "E 5" for c in e5), e5
    print("[OK] chords：候選和弦比對正確")


def test_timeline():
    # 模擬一段 solo：前 2 秒走 C 大三和弦音、後 2 秒走 A 小三和弦音
    notes = [
        make_note(2, 1, start=0.0, duration=0.5),   # C4
        make_note(1, 0, start=0.5, duration=0.5),   # E4
        make_note(1, 3, start=1.0, duration=0.5),   # G4
        make_note(1, 5, start=2.2, duration=0.5),   # A4
        make_note(2, 1, start=2.7, duration=0.5),   # C4
        make_note(1, 0, start=3.2, duration=0.5),   # E4
    ]
    segs = build_timeline(notes, window_sec=2.0)
    assert len(segs) == 2, segs
    assert segs[0].chords[0].name == "C maj", segs[0].chords
    assert segs[1].chords[0].name == "A min", segs[1].chords
    print("[OK] timeline：分段與候選和弦正確")
    # 印出一段 JSON 讓你看回傳長相
    import json
    print(json.dumps(timeline_to_dict(segs), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    test_tuning()
    test_chords()
    test_timeline()
    print("\n全部通過 ✅")
