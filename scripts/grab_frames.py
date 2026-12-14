"""下載影片（僅畫面串流，免安裝 ffmpeg）並抽出數張影格，供 CV 校準用。

用法（在 PYGuitar 根目錄，venv 已啟動）：
    python scripts\\grab_frames.py
    python scripts\\grab_frames.py https://www.youtube.com/watch?v=9XBzq1I0PAk

輸出：
    downloads/<id>.mp4          下載的影片（video-only，無聲，夠做辨識）
    frames/frame_XXXXXXms.png   每隔 interval 秒抽一張整幅影格

說明：只抓 video-only 單一串流可避開 ffmpeg 合併需求；OpenCV 直接讀 mp4。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import cv2

DOWNLOADS = Path("downloads")
FRAMES = Path("frames")
DEFAULT_URL = "https://www.youtube.com/watch?v=9XBzq1I0PAk"


def download_video_only(url: str, max_h: int = 1080) -> Path:
    DOWNLOADS.mkdir(exist_ok=True)
    out_tmpl = str(DOWNLOADS / "%(id)s.%(ext)s")
    # 優先 mp4/avc1（OpenCV 讀取最穩），退而求其次任何 <=max_h 的畫面串流
    fmt = (
        f"bv*[height<={max_h}][ext=mp4]/"
        f"bv*[height<={max_h}]/"
        f"b[height<={max_h}]"
    )
    cmd = [
        "yt-dlp", "-f", fmt, "-o", out_tmpl,
        "--print", "after_move:filepath", "--no-playlist", url,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return Path(r.stdout.strip().splitlines()[-1])


def extract_frames(video: Path, interval_sec: float = 1.0, max_frames: int = 20) -> int:
    FRAMES.mkdir(exist_ok=True)
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    step = max(1, int(fps * interval_sec))
    saved, idx = 0, 0
    while idx < total and saved < max_frames:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            break
        ms = int(idx / fps * 1000)
        cv2.imwrite(str(FRAMES / f"frame_{ms:06d}ms.png"), frame)
        saved += 1
        idx += step
    cap.release()
    print(f"抽出 {saved} 張影格到 {FRAMES.resolve()}（來源 fps={fps:.1f}）")
    return saved


if __name__ == "__main__":
    url = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_URL
    print("下載中…")
    video = download_video_only(url)
    print("已下載：", video)
    extract_frames(video)
