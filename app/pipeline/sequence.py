"""影片 → 完整音符序列（跨影格多數決）。

對影片密集取樣，每張可辨識影格讀出數字，再以『游標跳回最左=新小節』切段，
段內每個音符跨影格多數決取值、並用游標掃過的時間給時間戳。這能壓除單張辨識
的短暫性錯誤（游標遮擋、偶發混淆）。

狀態：可運作雛形。主旋律與時間能正確浮現，但仍有少數重複/誤判待清理
（去重、弦位穩定化）。詳見 README。
"""
from __future__ import annotations
from collections import defaultdict

import cv2
import numpy as np

from . import tab_cv as T
from . import fret_ocr
from ..music import make_note


def _detect(frame):
    g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    bt = T.find_tab_band(g)
    geom = T.detect_staff_lines(g, bt)
    cur = T.detect_cursor(frame, bt)
    digs = []  # (center_x, string, char, conf)
    # 直接重用 fret_ocr 的逐塊分類，但保留中心 x 與信心
    lines = geom.line_ys
    sc = geom.spacing / 13.8
    up, down = round(10 * sc), round(7 * sc)
    w_lo, w_hi = round(5 * sc), round(20 * sc)
    h_lo, h_hi = round(8 * sc), round(18 * sc)
    a_lo = round(22 * sc * sc)
    nearest = lambda fy: min(range(6), key=lambda s: abs(lines[s] - fy))
    for s, ly in enumerate(lines):
        top = ly - up
        strip = g[top: ly + down, :].copy()
        mask = np.zeros(strip.shape, np.uint8)
        mask[up - 1: up + 2, :] = 255
        strip = cv2.inpaint(strip, mask, 3, cv2.INPAINT_TELEA)
        bw = cv2.threshold(strip, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
        n, _, st, _ = cv2.connectedComponentsWithStats(bw, 8)
        for i in range(1, n):
            x, y, w, h, area = st[i]
            if not (w_lo <= w <= w_hi and h_lo <= h <= h_hi and area >= a_lo):
                continue
            if nearest(top + y + h / 2) != s:
                continue
            nm = fret_ocr.norm_gray(strip, (x, y, w, h))
            if nm is None:
                continue
            c, conf = fret_ocr.classify_glyph(nm)
            digs.append((x + w / 2, s + 1, c, conf))
    return geom.spacing, cur, digs


def notes_from_video(video_path: str, sample_sec: float = 0.12, tuning: str = "standard"):
    """影片 → [Note]（已跨影格投票、依時間排序）。"""
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    tot = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    step = max(1, int(fps * sample_sec))
    frames = []
    idx = 0
    while idx < tot:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, f = cap.read()
        if not ok:
            break
        if f.shape[0] >= 720 and T.has_tab(f):
            sp, cur, digs = _detect(f)
            frames.append((idx / fps, cur, digs, sp))
        idx += step
    cap.release()
    return _vote(frames, tuning)


def _vote(frames, tuning):
    if not frames:
        return []
    sp0 = float(np.median([fr[3] for fr in frames]))
    # 以游標跳回最左切小節
    segs, cur, prev = [], [], None
    for fr in frames:
        cx = fr[1]
        if prev is not None and cx >= 0 and cx < prev - sp0 * 3:
            if cur:
                segs.append(cur)
                cur = []
        cur.append(fr)
        if cx >= 0:
            prev = cx
    if cur:
        segs.append(cur)

    notes = []
    for seg in segs:
        sp = float(np.median([fr[3] for fr in seg]))
        cp = [(fr[1], fr[0]) for fr in seg if fr[1] >= 0]
        A = None
        if len(cp) >= 3:
            xs = np.array([p[0] for p in cp]); ts = np.array([p[1] for p in cp])
            if xs.max() - xs.min() > sp:
                A = np.polyfit(xs, ts, 1)

        # 收集本段所有偵測：(cx, string, char, weight)
        dets = []
        for t, curx, digs, _ in seg:
            for cx, s, c, conf in digs:
                if c == "x":
                    continue
                occl = curx >= 0 and abs(cx - curx) < sp * 0.9
                dets.append((cx, s, c, conf * (0.15 if occl else 1.0)))
        if not dets:
            continue

        # 僅以 x 聚成「音符欄」：相鄰偵測 x 間距 <= sp*0.55 視為同一欄
        dets.sort(key=lambda d: d[0])
        cols = [[dets[0]]]
        for d in dets[1:]:
            if d[0] - cols[-1][-1][0] <= sp * 0.55:
                cols[-1].append(d)
            else:
                cols.append([d])

        for col in cols:
            if len(col) < 3:                       # 整欄出現太少次→雜訊
                continue
            by_s = defaultdict(lambda: defaultdict(float))  # string -> char -> weight
            cnt = defaultdict(int)
            for cx, s, c, w in col:
                by_s[s][c] += w
                cnt[s] += 1
            maxc = max(cnt.values())
            cxm = float(np.median([d[0] for d in col]))
            onset = float(np.polyval(A, cxm)) if A is not None else None
            if onset is None:
                continue
            # 先算通過支持門檻的各弦與其品
            passing = {}
            for s, score in by_s.items():
                if cnt[s] >= max(3, maxc * 0.5):
                    passing[s] = int(max(score, key=score.get))
            # 豎線假陽性過濾：同一欄跨≥4弦，或同一品值跨≥3弦(游標/小節線)
            if len(passing) >= 4:
                continue
            if passing:
                from collections import Counter as _C
                if max(_C(passing.values()).values()) >= 3:
                    continue
            for s, fret in passing.items():
                notes.append((round(onset, 3), s, fret))
    # 去重：同弦、時間相近(<0.12s)且同品 → 視為同一音符
    notes.sort()
    dedup = []
    for n in notes:
        if dedup and dedup[-1][1] == n[1] and dedup[-1][2] == n[2] and abs(dedup[-1][0] - n[0]) < 0.12:
            continue
        dedup.append(n)
    notes = dedup
    # 轉成 Note（音高）
    out = []
    for onset, s, fret in notes:
        try:
            out.append(make_note(s, fret, start=onset, tuning=tuning))
        except ValueError:
            pass
    return out
