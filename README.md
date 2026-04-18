# Banana Batch

把遊戲橫幅封面批次重構為 **3:5 直式**的 Gemini 圖生圖工具。

目前為 **Phase 1（Gradio 單張測試）**：用少量圖調 prompt、驗畫質、確認流程；確認滿意後再接 Phase 2（CLI 批次，尚未實作）。

---

## 專案結構

```
bananaBatch/
├── app.py              # Gradio UI 入口（Phase 1）
├── core.py             # 核心模組：對照表、Gemini client、webp 壓縮
├── prompts.py          # Prompt 模板（6 步驟圖像重構指令）
├── requirements.txt
├── test_auth.py        # 金鑰驗證腳本（獨立執行）
├── test_generate.py    # 單張生成驗證
├── test_multi.py       # 多張連續生成驗證
└── images/             # 範例來源圖 + 對照表 xlsx
```

---

## 最小元件

全部定義於 `core.py` 與 `prompts.py`：

| 元件 | 位置 | 職責 |
|---|---|---|
| `GameMapping` | core.py:39 | 檔名 ↔ GAME_NAME 字典（`from_xlsx` / `from_csv` / `lookup`） |
| `GeminiClient` | core.py:97 | Gemini API 包裝，只有 `generate_image(src, prompt, model)` |
| `SafetyBlockedError` | core.py:93 | 被安全過濾擋下的例外（批次可 catch 跳過） |
| `save_as_webp_cwebp` | core.py:192 | 輸出 webp，優先用系統 `cwebp`，沒有退回 Pillow |
| `build_output_filename` | core.py:226 | `12259.png` → `12259_3x5.webp` |
| `DEFAULT_PROMPT` | prompts.py:7 | 6 步驟 prompt 模板，內含 `{GAME_NAME}` 佔位符 |
| `render_prompt` | prompts.py:50 | 把 `{GAME_NAME}` 替換成實際遊戲名 |

---

## 處理流程（Pipeline）

依 `app.py:72 generate()` 追：

```
① 載入對照表  GameMapping.from_xlsx/csv        → {檔名: GAME_NAME}
② 上傳圖      _mapping.lookup(filename)        → 自動填入 GAME_NAME
③ 組 prompt   render_prompt(template, name)    → 取代 {GAME_NAME}
④ API 呼叫    GeminiClient.generate_image(img, prompt, model)
                ├─ PIL → PNG bytes (core.py:134)
                ├─ types.Part.from_bytes + prompt
                ├─ ThreadPoolExecutor 包 120 秒 timeout (core.py:149)
                ├─ 檢查 prompt_feedback.block_reason
                └─ 從 candidates[].content.parts[].inline_data.data 取圖
⑤ 輸出        save_as_webp_cwebp(img, path, quality)
                ├─ 先存 PNG 暫存
                ├─ subprocess cwebp -q N -m 6
                └─ FileNotFoundError → Pillow 退回
⑥ 檔名        build_output_filename(src)       → <stem>_3x5.webp
```

### 關鍵設計決策

- **延遲 import `google.genai`**（core.py:109）：UI 啟動快。
- **ThreadPoolExecutor 包 timeout**（core.py:149-157）：SDK 無原生 timeout 參數，用 future 強制拋 `TimeoutError`，避免批次被單張卡死。
- **三個模型選項**（core.py:30-34）：Flash 3.1（便宜快，預設）、Pro 3（品質最高）、Flash 2.5（舊版，免費層可用）。
- **GeminiClient 單例**（app.py:65 `get_client()`）：避免每次生成重建 client。

---

## Prompt 6 步驟（圖像調整的真正邏輯）

**圖像「調整」的指令全在 prompt 裡，由 Gemini 模型執行。** Python 只做 I/O 與 API 呼叫。

| 步驟 | prompts.py 行號 | 指令摘要 |
|---|---|---|
| **STEP 1** | prompts.py:9 | 偵測並**移除**既有遊戲標題（含 logo/藝術字），inpaint 還原背景。不確定就移除 |
| **STEP 2** | prompts.py:20 | 移除外框、圓角邊、裝飾邊 |
| **STEP 3** | prompts.py:23 | **保留**其他原生文字（slogan、`PLAYER \| BANKER`、`x1000`、`Live` 標…） |
| **STEP 4** | prompts.py:26 | 重構為 3:5 直式：保風格/角色、重畫背景（不能單純裁切）、底部同色系漸層（底 0% → 60% 處漸透明）、主角占上 2/3 |
| **STEP 5** | prompts.py:35 | 加回新標題：白色粗體無襯線全大寫、**字高固定 ~8% 圖高**（批次統一）、寬超過 85% 自動斷行（不縮字）、置中、置於下 1/3 |
| **STEP 6** | prompts.py:44 | 輸出 3:5 直式，無外框無圓角無浮水印 |

---

## 環境需求

- Python 3.10+
- 系統指令（選用）：`cwebp`（`brew install webp`）— 沒裝會退回 Pillow 壓縮
- Gemini API key

### 環境變數

於 `~/.config/gemini/.env` 或專案根目錄 `.env` 設定：

```
GEMINI_API_KEY=AIza...
```

載入順序（core.py:25-26）：專案 `.env` → 使用者家目錄 `.env`（後者覆蓋前者）。

---

## 安裝與啟動

### 第一次 setup（或換電腦）

```bash
cd "bananaBatch"
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
# 確認 ~/.config/gemini/.env 或專案 .env 有 GEMINI_API_KEY
.venv/bin/python app.py
# → http://127.0.0.1:7860
```

### 日常啟動（最常用）

```bash
cd "/Users/dorisyu/Desktop/thinkingTest/ bananaBatch"
.venv/bin/python app.py
```

- 瀏覽器開 <http://127.0.0.1:7860>
- 停止：`Ctrl+C`

### 背景啟動（關掉 terminal 也繼續跑）

```bash
cd "/Users/dorisyu/Desktop/thinkingTest/ bananaBatch"
nohup .venv/bin/python app.py > /tmp/gradio_bananabatch.log 2>&1 &
```

停止：

```bash
lsof -ti:7860 | xargs kill
```

### 改過 `.py` 檔後要重啟

Python 是 cached import，改 `core.py` / `prompts.py` / `app.py` **必須重啟**才生效：

```bash
lsof -ti:7860 | xargs kill    # 停舊的
.venv/bin/python app.py       # 啟新的
```

> Gradio 的 UI 文字（例如 Prompt 模板欄）即時編輯不用重啟；但模組級變數（如 `DEFAULT_PROMPT` 預設值）會 fallback 到舊版本直到重啟。

### 小技巧：啟用 venv 後可直接用 `python`

```bash
source .venv/bin/activate
python app.py
# 結束後：
deactivate
```

---

## 對照表格式

Excel 或 CSV，必須包含兩欄：

| 檔名 | GAME_NAME |
|---|---|
| 12259.png | SUPER ACE |
| 45.jpg | FORTUNE GEMS |

對照表透過 UI 第 ① 欄上傳；上傳圖片後 UI 會自動從檔名查表填入遊戲名。

---

## 已知限制

- Phase 2（CLI 批次處理）尚未實作 — 目前只能透過 Gradio UI 單張處理
- GeminiClient 是模組級單例，**不是 thread-safe**（單使用者 OK，多人同時用 Gradio 會有 race）
- cwebp subprocess 呼叫沒有 timeout（極少數情況可能 hang）
- Prompt 模板改動沒有版本控制機制
