"""PYGuitar ML 微服務（FastAPI）。

MVP 階段提供兩個分析端點：
  POST /analyze/notes  —— 直接傳入音符序列，回傳和弦時間軸（現在就能跑，無需影片）
  POST /analyze/video  —— 傳入 YouTube 網址，跑完整 pipeline（CV 校準完成後開通）

架構：Vue 前端 → C# ASP.NET API 閘道 → 本服務（Python）。
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .music import make_note, detect_scale, detect_position, TUNINGS
from .pipeline import build_timeline, timeline_to_dict
from .schemas import AnalyzeNotesRequest, AnalyzeResponse, AnalyzeVideoRequest


def _notes_out(notes) -> list[dict]:
    """Note 物件 → 可序列化的音符序列（依時間排序）。"""
    return [
        {"name": n.name, "midi": n.midi, "start": round(n.start, 3),
         "string": n.string, "fret": n.fret}
        for n in sorted(notes, key=lambda n: n.start)
    ]


def _build_response(notes, tuning: str, window_sec: float, top_n: int = 3) -> AnalyzeResponse:
    """由音符序列組出完整回應（時間軸 + 音符 + 調性 + 把位 + 空弦）。"""
    segments = build_timeline(notes, window_sec=window_sec, top_n=top_n)
    scale = detect_scale(notes)
    scale_out = None if scale is None else {
        "root_pc": scale.root_pc, "mode": scale.mode, "name": scale.name,
        "scale_pcs": scale.scale_pcs, "confidence": scale.confidence,
    }
    opens = list(TUNINGS.get(tuning, TUNINGS["standard"]))
    return AnalyzeResponse(
        tuning=tuning,
        segments=timeline_to_dict(segments),
        notes=_notes_out(notes),
        scale=scale_out,
        position=detect_position(notes),
        open_strings=opens,
    )

app = FastAPI(title="PYGuitar ML Service", version="0.1.0")

# 開發期允許前端跨來源呼叫；上線請改成白名單
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 伺服前端（同源）：http://127.0.0.1:8000/app/
_frontend = Path(__file__).resolve().parent.parent / "frontend"
if _frontend.is_dir():
    app.mount("/app", StaticFiles(directory=str(_frontend), html=True), name="frontend")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "pyguitar", "version": app.version}


@app.post("/analyze/notes", response_model=AnalyzeResponse)
def analyze_notes(req: AnalyzeNotesRequest) -> AnalyzeResponse:
    """由音符序列直接推和弦時間軸 —— 用來驗證樂理核心，不需影片。"""
    try:
        notes = [
            make_note(
                n.string, n.fret,
                start=n.start, duration=n.duration, tuning=req.tuning,
            )
            for n in req.notes
        ]
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return _build_response(notes, req.tuning, req.window_sec, req.top_n)


@app.post("/analyze/video", response_model=AnalyzeResponse)
def analyze_video(req: AnalyzeVideoRequest) -> AnalyzeResponse:
    """完整 pipeline（實驗性）：下載 → 逐影格辨識 → 跨影格投票 → 轉音高 → 候選和弦。

    主旋律與時間能正確浮現，但辨識仍有少數重複/誤判待清理（見 README）。
    需系統已安裝 yt-dlp，且影片為 HanSoloGuitar 風格的乾淨數位捲動 tab。
    """
    import tempfile
    from .pipeline.download import download_video
    from .pipeline.sequence import notes_from_video

    try:
        path = download_video(req.url, tempfile.gettempdir())
    except Exception as e:  # yt-dlp 失敗
        raise HTTPException(status_code=502, detail=f"影片下載失敗：{e}")

    notes = notes_from_video(str(path), tuning=req.tuning)
    if not notes:
        raise HTTPException(status_code=422, detail="未在影片中偵測到可辨識的六線譜")
    return _build_response(notes, req.tuning, req.window_sec)
