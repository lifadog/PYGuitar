# PYGuitar

輸入 YouTube 電吉他 solo 影片網址，自動辨識畫面中的六線譜（吉他 tab），
轉換為音高、推算各段落可能的和弦，並於 24 品指板上標示把位與音階指形。

前端提供兩種檢視：和弦時間軸，以及指板（把位、音階指形，並隨播放標示當前彈奏格）。

本專案為開發中（work in progress）。主要流程已可端到端執行，惟辨識準確度尚未達到可直接輸出正式樂譜的程度，詳見「目前進度」與「已知問題與限制」。

---

## 功能流程

```
YouTube URL
   │  yt-dlp 下載（強制 H.264）
   ▼
影格取樣 ── 偵測有無六線譜 ── 定位六條弦線、藍色播放游標、黃色反白小節
   │                               │
   │                               ▼
   │                    沿弦線切出各品格數字方塊
   │                               │
   │                    HOG 特徵 + SVM 分類（0–9，含非數字拒絕類）
   │                               ▼
   │               跨影格多數決（避開游標遮擋）→ (時間, 弦, 品) 序列
   ▼                               │
(弦,品) → 音高  ──────────────────┤
   │                               ▼
   │                    分窗推候選和弦、偵測調性（Krumhansl）、偵測把位
   ▼                               │
                    JSON ── Vue 前端（和弦時間軸 + 指板）
```

採用視覺讀譜而非音訊採譜的原因：電吉他的失真與效果器會使音訊音高偵測大量誤判，
而畫面上的六線譜為確定性來源（第幾弦第幾品對應唯一音高），對此類影片較為可靠。

---

## 目前進度

### 已可運作並經驗證

| 模組 | 說明 |
|------|------|
| `app/music/tuning.py` | (弦,品) → 音高，確定性映射（standard / drop_d / eb_standard） |
| `app/music/chords.py` | 一組音 → 排序後的候選和弦 |
| `app/music/analysis.py` | 調性偵測（Krumhansl 金鑰輪廓）、把位偵測 |
| `app/pipeline/tab_cv.py` | 白底譜帶、六線幾何、`has_tab`、游標／反白、數字分割（720p/1080p 自適應） |
| `app/pipeline/fret_ocr.py` | 數字辨識 HOG + SVM，模型 `fret_clf.joblib`（兩支影片約 1.6 萬樣本，0–9 完整，交叉驗證 0.93） |
| `app/pipeline/sequence.py` | 跨影格多數決，產生整首 (時間,弦,品) 序列 |
| `app/pipeline/timeline.py` | 音符序列 → 時間窗分段、每段候選和弦 |
| `app/main.py` | FastAPI：`/analyze/notes`、`/analyze/video`（實驗性）、`/app/` 伺服前端 |
| `frontend/index.html` | 單檔 Vue 3（CDN）：和弦時間軸、24 品指板 |

### 準確度現況

- 單張乾淨數字的辨識大多正確（例：已知小節 `6 8 8 5` 全數正確）。
- 整首序列的主旋律與時間能正確呈現，惟仍存在少數重複、弦位偶爾跳動、個別 8↔9 誤判，尚未達到可直接輸出樂譜的程度。
- 自動把位偵測邏輯正確，但易受辨識雜訊影響（見下），前端提供手動微調。

### 架構現況

目前為 Python（FastAPI）搭配單檔 Vue 前端。原規劃之 C# ASP.NET 閘道層尚未實作（見路線圖）。

---

## 已知問題與限制

1. 六線譜 OCR 無現成方案。標準五線譜有 Audiveris，但吉他 tab 的 OMR 屬研究級題目；`tesseract` 對此類小字不可用，故改為自行訓練 HOG + SVM 分類器。
2. 解析度影響甚鉅。720p 下品格數字僅約 10px，辨識不穩定；改用 1080p（數字放大約 1.5 倍）後方可行。
3. 藍色播放游標會遮住數字，造成該格誤判；以跨影格多數決避開受遮擋影格處理。
4. 辨識雜訊外溢至把位偵測。細豎線與節奏符桿易被誤判為「1」，使自動把位偏移；根因在辨識而非把位邏輯，需以擴充訓練資料改善，前端先以手動微調補足。
5. 偶發 8↔9 混淆（字形相近且受壓縮模糊影響），多數決可降低但未完全消除。
6. 節奏為近似值。精確時值需解析數字下方符桿，目前以相鄰音符起點間隔推估。
7. 由 solo 推算和弦本質上具模糊性。單音可對應多個和弦，故僅輸出候選和弦；取得伴奏實際進行需另行結合音訊分析。
8. AV1 編碼問題。yt-dlp 預設可能下載 AV1，OpenCV 無法解碼，故下載格式強制為 H.264（avc1）。
9. 僅對特定譜風校準。目前針對乾淨數位捲動式 tab 校準，更換其他譜式（如 Songsterr、紙本）需重新校準。
10. 尚未與影片播放同步。指板之當前彈奏標示由頁面內播放軸驅動，未接 YouTube 播放時間（可以 IFrame API 補足）。
11. 下載 YouTube 內容涉及其服務條款，自架或公開服務請自行評估合規性。

---

## 快速開始

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1          # Windows PowerShell
pip install -r requirements.txt

# 樂理核心自我測試（不需額外套件）
python -m tests.test_music

# 啟動服務
uvicorn app.main:app --reload
```

- 開啟 http://127.0.0.1:8000/app/ ，按「載入範例」即可檢視效果（內附已辨識完成之範例結果，無需等待辨識）。
- 「分析影片」會實際下載並辨識（需時數分鐘，須先安裝 requirements）。
- API 文件：http://127.0.0.1:8000/docs
- 產生或更新辨識用影格：`python scripts\grab_frames.py <YouTube URL>`

---

## 專案結構

```
PYGuitar/
├─ app/
│  ├─ main.py                FastAPI：/analyze/notes、/analyze/video、/app 前端
│  ├─ schemas.py             API 進出資料模型
│  ├─ music/                 樂理核心（確定性）
│  │  ├─ tuning.py           (弦,品) → 音高
│  │  ├─ chords.py           音集 → 候選和弦
│  │  └─ analysis.py         調性（Krumhansl）、把位偵測
│  └─ pipeline/
│     ├─ download.py         yt-dlp 封裝（強制 H.264）
│     ├─ tab_cv.py           六線譜 CV：譜帶／六線／游標／反白／數字分割
│     ├─ fret_ocr.py         數字辨識（HOG + SVM）
│     ├─ fret_clf.joblib     訓練完成之分類器
│     ├─ sequence.py         跨影格多數決，產生完整音符序列
│     └─ timeline.py         音符 → 時間軸、候選和弦
├─ frontend/
│  ├─ index.html             Vue 3 單檔前端（和弦時間軸、指板）
│  └─ sample_result.json     範例辨識結果
├─ scripts/grab_frames.py    下載影片與抽幀工具
├─ tests/test_music.py       樂理核心測試
└─ requirements.txt
```

---

## 路線圖

- [x] 樂理核心、時間軸、FastAPI（端到端驗證）
- [x] CV：譜帶／六線／has_tab／游標／反白／數字分割（真實影格驗證）
- [x] 數字辨識 HOG + SVM（0–9，交叉驗證 0.93）
- [x] 跨影格多數決、`/analyze/video` 端到端
- [x] 序列清理：去重、弦位穩定化、豎線假陽性過濾
- [x] 前端：和弦時間軸、24 品指板（把位／音階指形／當前彈奏格）
- [x] 調性偵測（Krumhansl）、把位偵測
- [ ] 擴充訓練影片，降低誤判並提升對不同譜風之通用性
- [ ] 節奏量化精緻化（解析符桿取得精確時值）
- [ ] 與 YouTube 播放同步（IFrame API）
- [ ] 前端遷移至正式 Vite 專案
- [ ] C# ASP.NET 閘道：任務佇列、使用者、辨識結果快取
- [ ] 進階：表情記號（推弦／圓滑／顫音）、結合音訊之和弦偵測
