"""品格數字辨識（HOG + SVM）。

對 segment 出的數字塊做灰階正規化 → HOG 特徵 → SVM 分類（含 'x' 非數字拒絕類）。
模型 fret_clf.joblib 由兩支 HanSoloGuitar 風格影片的約 1.6 萬樣本訓練（0～9 完整）。

注意：此為「單張影格」辨識。游標正下方的數字會被藍線遮住而偶爾誤判，
偶發 8↔9 混淆——這些短暫性錯誤需由跨影格多數決（見 cross_frame）壓除。
"""
from __future__ import annotations
from pathlib import Path

try:
    import cv2
    import numpy as np
    import joblib
    from skimage.feature import hog
except ImportError:
    cv2 = None

_MODEL = None
CANVAS = (24, 32)


def _load():
    global _MODEL
    if _MODEL is None:
        _MODEL = joblib.load(str(Path(__file__).with_name("fret_clf.joblib")))
    return _MODEL


def _feat(img):
    return hog(img, orientations=9, pixels_per_cell=(6, 6),
               cells_per_block=(2, 2), block_norm="L2-Hys")


def norm_gray(strip_gray, box):
    """灰階正規化：裁切、拉平背景、去斜、置中到固定尺寸（數字亮、背景 0）。"""
    x, y, w, h = box
    sub = strip_gray[max(0, y - 3): y + h + 3, max(0, x - 3): x + w + 3]
    inv = 255 - sub
    inv = cv2.normalize(inv, None, 0, 255, cv2.NORM_MINMAX)
    b = cv2.threshold(inv, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    ys, xs = np.where(b > 0)
    if len(xs) < 8:
        return None
    inv = inv[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    b = b[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    m = cv2.moments(b)
    if abs(m["mu02"]) > 1e-2:
        skew = m["mu11"] / m["mu02"]
        M = np.float32([[1, skew, -0.5 * inv.shape[0] * skew], [0, 1, 0]])
        inv = cv2.warpAffine(inv, M, (inv.shape[1], inv.shape[0]), flags=cv2.INTER_LINEAR)
    hh, ww = inv.shape
    CW, CH = CANVAS
    s = min((CW - 4) / ww, (CH - 4) / hh)
    nw, nh = max(1, int(ww * s)), max(1, int(hh * s))
    canv = np.zeros((CH, CW), np.uint8)
    oy, ox = (CH - nh) // 2, (CW - nw) // 2
    canv[oy:oy + nh, ox:ox + nw] = cv2.resize(inv, (nw, nh), interpolation=cv2.INTER_AREA)
    return canv


def classify_glyph(norm_img):
    """單一正規化 glyph → (字元, 信心)。字元為 '0'-'9' 或 'x'(非數字)。"""
    clf = _load()
    pr = clf.predict_proba([_feat(norm_img)])[0]
    k = int(pr.argmax())
    return clf.classes_[k], float(pr[k])


def recognize_frets(frame, geom, min_conf: float = 0.5):
    """整張影格 → [(center_x, string, fret_str)]。多位數已合併。"""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    lines = geom.line_ys
    sc = geom.spacing / 13.8
    up, down = round(10 * sc), round(7 * sc)
    w_lo, w_hi = round(5 * sc), round(20 * sc)
    h_lo, h_hi = round(8 * sc), round(18 * sc)
    a_lo = round(22 * sc * sc)
    nearest = lambda fy: min(range(6), key=lambda s: abs(lines[s] - fy))
    cand = []
    for s, ly in enumerate(lines):
        top = ly - up
        strip = gray[top: ly + down, :].copy()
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
            nm = norm_gray(strip, (x, y, w, h))
            if nm is None:
                continue
            c, conf = classify_glyph(nm)
            if c == "x" or conf < min_conf:
                continue
            cand.append((x, s + 1, c))
    cand.sort()
    res = []
    for x, s, c in cand:
        if res and res[-1][1] == s and x - res[-1][3] <= round(11 * sc):
            res[-1][2] += c
            res[-1][3] = x
        else:
            res.append([x, s, c, x])
    return [(r[0], r[1], r[2]) for r in res]
