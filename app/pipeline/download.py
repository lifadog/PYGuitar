"""YouTube 影片下載（yt-dlp 封裝）。

注意：下載 YouTube 影片屬於其服務條款的灰色地帶，自架服務請自行評估。
本模組只負責把指定網址的影片抓到本地暫存，供後續抽幀使用。
"""
from __future__ import annotations

import subprocess
from pathlib import Path


def download_video(url: str, out_dir: str | Path, *, max_height: int = 720) -> Path:
    """用 yt-dlp 下載影片，回傳本地檔案路徑。

    需求：系統已安裝 yt-dlp（pip install yt-dlp）。
    max_height 限制解析度以加速；譜帶辨識通常 720p 已足夠，太高反而慢。
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_tmpl = str(out_dir / "%(id)s.%(ext)s")

    # 強制 H.264(avc1)：OpenCV 無法解 AV1。辨識只需畫面，取 video-only 免合併。
    fmt = (
        f"bv*[height<={max_height}][vcodec^=avc1]/"
        f"bv*[height<={max_height}][ext=mp4]/"
        f"b[height<={max_height}]"
    )
    cmd = [
        "yt-dlp",
        "-f", fmt,
        "-o", out_tmpl,
        "--print", "after_move:filepath",
        "--no-playlist",
        url,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    path = result.stdout.strip().splitlines()[-1]
    return Path(path)
