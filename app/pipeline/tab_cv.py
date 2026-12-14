"""影格 → 六線譜辨識（OpenCV）。

本模組已針對 HanSoloGuitar 風格的乾淨數位捲動 tab 校準（1280×720 樣本）。
各函式狀態：

  已校準可用：
    find_tab_band()        白底譜帶的上緣偵測
    detect_staff_lines()   六條 TAB 線的 y 座標（凹點法，跨影格穩定）
    has_tab()              判斷此影格有無六線譜（對應「偵測畫面有無 tab」）
    detect_cursor()        藍色播放游標的 x（時間軸來源）
    detect_highlight()     黃色反白當前小節的 x 範圍
    segment_digits()       切出每個品格數字方塊並指派弦

  待完成（需 1080p 來源 + 模板比對）：
    recognize_frets()      數字辨識；720p 下字高僅約 10px 不敷辨識，詳見 README

座標系：string 1 = 最上線 = 最細弦(高音E)，string 6 = 最下線 = 最粗弦(低音E)。
"""
from __future__ import annotations

from dataclasses import dataclass, field

try:
    import cv2
    import numpy as np
except ImportError:  # 允許未裝 OpenCV 時 import（例如只測樂理核心）
    cv2 = None
    np = None


@dataclass
class StaffGeometry:
    band_top: int
    line_ys: list[int]              # 六條線的絕對 y（由上而下：第1弦→第6弦）
    spacing: float
    def nearest_string(self, y: float) -> int:
        """給一個 y，回傳最接近的弦號（1–6）。"""
        return min(range(6), key=lambda s: abs(self.line_ys[s] - y)) + 1


@dataclass
class DigitBox:
    x: int
    string: int
    bbox: tuple[int, int, int, int]  # (x, y, w, h) 於整張影格座標


def _require_cv():
    if cv2 is None:
        raise RuntimeError("需要 opencv-python；請先 pip install opencv-python-headless")


def find_tab_band(gray) -> int:
    """回傳白底譜帶的上緣 y。作法：下方 45% 區域中找最長一段高亮度連續列。"""
    _require_cv()
    H = gray.shape[0]
    lo = int(H * 0.55)
    bright = (gray.mean(axis=1) > 195).astype(int)
    best_start, best_len, cur_start, cur_len = lo, 0, None, 0
    for y in range(lo, H):
        if bright[y]:
            cur_start = y if cur_start is None else cur_start
            cur_len += 1
            if cur_len > best_len:
                best_start, best_len = cur_start, cur_len
        else:
            cur_start, cur_len = None, 0
    return best_start if best_len > 20 else int(H * 0.66)


def detect_staff_lines(gray, band_top: int | None = None) -> StaffGeometry:
    """偵測六條 TAB 線（白底中比周圍暗的六個等距凹點）。"""
    _require_cv()
    H, W = gray.shape[:2]
    if band_top is None:
        band_top = find_tab_band(gray)

    rm = gray[band_top:H, :].astype(float).mean(axis=1)
    rms = np.convolve(rm, np.ones(3) / 3, "same")
    base = float(np.median(rms))

    # 所有明顯凹點（比白基準暗 >10）
    dips = [
        band_top + i
        for i in range(2, len(rms) - 2)
        if rms[i] < rms[i - 1] and rms[i] <= rms[i + 1] and rms[i] < base - 10
    ]
    # 從凹點中找「6 條等距」的最佳序列。間距依影像高度自適應
    # （720p 樣本實測線距 13.8px ≈ 0.019*H，取 ±35% 容忍）
    gap_lo, gap_hi = 0.013 * H, 0.026 * H
    best: list[int] = []
    for i in range(len(dips)):
        seq = [dips[i]]
        for j in range(i + 1, len(dips)):
            gap = dips[j] - seq[-1]
            if gap_lo <= gap <= gap_hi:
                seq.append(dips[j])
            elif gap > gap_hi:
                break
        if len(seq) > len(best):
            best = seq
        if len(best) >= 6:
            break
    line_ys = best[:6]
    spacing = (
        sum(line_ys[i + 1] - line_ys[i] for i in range(len(line_ys) - 1)) / (len(line_ys) - 1)
        if len(line_ys) > 1 else 0.0
    )
    return StaffGeometry(band_top=band_top, line_ys=line_ys, spacing=spacing)


def has_tab(frame) -> bool:
    """判斷此影格是否含六線譜（白底帶 + 偵測到 6 條等距線）。

    對應需求的「一旦影片中出現吉他六線譜就識別」：片頭標題卡會回傳 False。
    """
    _require_cv()
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    band_top = find_tab_band(gray)
    if gray[band_top:, :].mean() < 150:   # 下方不是白底 → 無 tab
        return False
    geom = detect_staff_lines(gray, band_top)
    H = gray.shape[0]
    return len(geom.line_ys) == 6 and 0.013 * H <= geom.spacing <= 0.026 * H


def detect_cursor(frame, band_top: int) -> int:
    """藍色播放游標的 x（取藍色在各欄的最強處）。回傳 -1 表示找不到。"""
    _require_cv()
    H = frame.shape[0]
    hsv = cv2.cvtColor(frame[band_top:H, :], cv2.COLOR_BGR2HSV)
    blue = cv2.inRange(hsv, (100, 80, 80), (130, 255, 255))
    col = blue.sum(axis=0)
    return int(col.argmax()) if col.max() > 0 else -1


def detect_highlight(frame, band_top: int) -> tuple[int, int] | None:
    """黃色反白（當前小節）的 x 範圍。回傳 None 表示找不到。"""
    _require_cv()
    H = frame.shape[0]
    hsv = cv2.cvtColor(frame[band_top:H, :], cv2.COLOR_BGR2HSV)
    yellow = cv2.inRange(hsv, (20, 40, 180), (40, 255, 255))
    col = yellow.sum(axis=0)
    if col.max() == 0:
        return None
    cols = np.where(col > col.max() * 0.5)[0]
    return int(cols.min()), int(cols.max())


def segment_digits(frame, geom: StaffGeometry) -> list[DigitBox]:
    """沿每條弦線取窄帶，切出品格數字方塊（切掉往下的節奏符桿）。

    回傳每個數字塊的 x、所屬弦、bbox。數字「內容」交給 recognize_frets。
    """
    _require_cv()
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    # 尺寸參數依線距縮放（720p 樣本線距 13.8px 為基準），以支援 720p/1080p
    sc = (geom.spacing / 13.8) if geom.spacing else 1.0
    up = round(10 * sc)                 # 數字略高於線，窄帶上緣
    down = round(7 * sc)                # 窄帶下緣
    gap_merge = round(5 * sc)
    w_lo, w_hi = round(4 * sc), round(16 * sc)
    h_lo, h_hi = round(7 * sc), round(16 * sc)
    area_lo = round(18 * sc * sc)

    out: list[DigitBox] = []
    for s, ly in enumerate(geom.line_ys, start=1):
        strip = gray[ly - up: ly + down, :].copy()
        strip[up - 1: up + 2, :] = 255            # 塗掉線本身
        bw = cv2.threshold(strip, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
        n, _, st, _ = cv2.connectedComponentsWithStats(bw, 8)
        boxes = [
            [st[i][0], st[i][1], st[i][2], st[i][3]]
            for i in range(1, n)
            if w_lo <= st[i][2] <= w_hi and h_lo <= st[i][3] <= h_hi and st[i][4] >= area_lo
        ]
        boxes.sort()
        # 合併相鄰 → 多位數（如 10、11）
        merged: list[list[int]] = []
        for b in boxes:
            if merged and b[0] - (merged[-1][0] + merged[-1][2]) <= gap_merge:
                px, py, pw, ph = merged[-1]
                nx, ny = min(px, b[0]), min(py, b[1])
                merged[-1] = [nx, ny, max(px + pw, b[0] + b[2]) - nx, max(py + ph, b[1] + b[3]) - ny]
            else:
                merged.append(b[:])
        for x, y, w, h in merged:
            out.append(DigitBox(x=x, string=s, bbox=(x, (ly - up) + y, w, h)))
    out.sort(key=lambda d: d.x)
    return out


def recognize_frets(frame, geom: StaffGeometry, min_conf: float = 0.5):
    """整張影格 → [(center_x, 弦, 品)]。委派給 fret_ocr（HOG + SVM 模型）。

    單張辨識；游標遮擋與偶發混淆需由跨影格多數決壓除。
    """
    from . import fret_ocr
    return fret_ocr.recognize_frets(frame, geom, min_conf=min_conf)
