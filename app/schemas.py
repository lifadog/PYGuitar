"""FastAPI 的請求/回應資料模型（Pydantic v2）。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class NoteIn(BaseModel):
    string: int = Field(ge=1, le=6, description="1=最細(高音E) … 6=最粗(低音E)")
    fret: int = Field(ge=0)
    start: float = 0.0
    duration: float = 0.0


class AnalyzeNotesRequest(BaseModel):
    notes: list[NoteIn]
    tuning: str = "standard"
    window_sec: float = 2.0
    top_n: int = 3


class AnalyzeVideoRequest(BaseModel):
    url: str
    tuning: str = "standard"
    window_sec: float = 2.0


class ChordOut(BaseModel):
    name: str
    root_pc: int
    quality: str
    score: float


class SegmentOut(BaseModel):
    start: float
    end: float
    notes: list[str]
    chords: list[ChordOut]


class NoteOut(BaseModel):
    name: str       # 例如 "C#4"
    midi: int
    start: float    # 起始秒數
    string: int
    fret: int


class ScaleOut(BaseModel):
    root_pc: int
    mode: str              # "major" | "minor"
    name: str
    scale_pcs: list[int]
    confidence: float


class AnalyzeResponse(BaseModel):
    tuning: str
    segments: list[SegmentOut]
    notes: list[NoteOut] = []          # 依時間排序的音符序列
    scale: ScaleOut | None = None      # 偵測到的調性/音階
    position: int = 0                  # 主要把位起始品
    open_strings: list[int] = []       # 第1→6弦空弦 MIDI（供指板算每格音高）
