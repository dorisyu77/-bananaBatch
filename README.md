# Banana Batch

把遊戲橫幅封面批次重構為 **3:5 直式**的 Gemini 圖生圖工具。

目前為 **Phase 1（Gradio 單張測試）**：用少量圖調 prompt、驗畫質、確認流程；確認滿意後再接 Phase 2（CLI 批次，尚未實作）。

---

## 專案結構

```
bananaBatch/
├── app.py              # Gradio UI 入口（Phase 1）
├── core.py             # 核心模組：對照表、Gemini client、webp 壓縮、費用估算
├── prompts.py          # Prompt 模板（6 步驟圖像重構指令）
├── PRICE.md            # 計費方式說明（單價、token、失敗處理）
├── requirements.txt
└── images/             # 範例來源圖 + 對照表 xlsx
```

---

## 最小元件

全部定義於 `core.py` 與 `prompts.py`：

| 元件 | 位置 | 職責 |
|---|---|---|
| `MODEL_PRICING` | core.py:44 | 三模型 per-1M-token 單價（Standard tier） |
| `GenerationResult` | core.py:52 | `generate_image` 的回傳：`image` + `usage_metadata` |
| `estimate_cost_usd` | core.py:59 | 依 `MODEL_PRICING` 把 usage 換算為 USD |
| `GameMapping` | core.py:74 | 檔名 ↔ GAME_NAME 字典（`from_xlsx` / `from_csv` / `lookup`） |
| `SafetyBlockedError` | core.py:128 | 被安全過濾擋下的例外（攜帶 `usage`，批次可 catch 跳過） |
| `GeminiClient` | core.py:140 | Gemini API 包裝，只有 `generate_image(src, prompt, model)` |
| `save_as_webp_cwebp` | core.py:246 | 輸出 webp，優先用系統 `cwebp`，沒有退回 Pillow |
| `build_output_filename` | core.py:285 | `12259.png` → `12259.webp` |
| `DEFAULT_PROMPT` | prompts.py:7 | 6 步驟 prompt 模板，內含 `{GAME_NAME}` 佔位符 |
| `render_prompt` | prompts.py:50 | 把 `{GAME_NAME}` 替換成實際遊戲名 |

---

## 處理流程（Pipeline）

依 `app.py:97 generate()` 追：

```
① 載入對照表  GameMapping.from_xlsx/csv        → {檔名: GAME_NAME}
② 上傳圖      _mapping.lookup(filename)        → 自動填入 GAME_NAME
③ 組 prompt   render_prompt(template, name)    → 取代 {GAME_NAME}
④ API 呼叫    GeminiClient.generate_image(img, prompt, model)
                ├─ PIL → PNG bytes
                ├─ types.Part.from_bytes + prompt
                ├─ ThreadPoolExecutor 包 120 秒 timeout (core.py:192)
                ├─ 檢查 prompt_feedback.block_reason
                ├─ 從 candidates[].content.parts[].inline_data.data 取圖
                └─ 回傳 GenerationResult(image, usage) — usage 用於費用估算
⑤ 輸出        save_as_webp_cwebp(img, path, quality)
                ├─ 先存 PNG 暫存
                ├─ subprocess cwebp -q N -m 6
                └─ FileNotFoundError → Pillow 退回
⑥ 檔名        build_output_filename(src)       → <stem>.webp
```

### 關鍵設計決策

- **延遲 import `google.genai`**（core.py:152）：UI 啟動快。
- **ThreadPoolExecutor 包 timeout**（core.py:192-200）：SDK 無原生 timeout 參數，用 future 強制拋 `TimeoutError`，避免批次被單張卡死。
- **三個模型選項**（core.py:35-39）：Flash 3.1（便宜快，預設）、Pro 3（品質最高）、Flash 2.5（舊版，免費層可用）。
- **GeminiClient 單例**（app.py `get_client()`）：避免每次生成重建 client。
- **UI 費用估算**（core.py:44-65、app.py:75）：抓 `response.usage_metadata` 乘 `MODEL_PRICING` 換算 USD，UI 右欄顯示本次金額。失敗時若 `SafetyBlockedError` 攜帶 usage 也照樣估並加 ⚠️。詳見 `PRICE.md`。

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

## 費用估算

每次點「🚀 生成」後，UI 右欄會顯示本次的估算費用（USD）、使用模型、input / output / total tokens。

**三模型單價**（Standard tier，USD per 1M tokens）：

| 模型 | Input | Output |
|---|---:|---:|
| `gemini-3.1-flash-image-preview` | 0.50 | 60.00 |
| `gemini-3-pro-image-preview` | 2.00 | 120.00 |
| `gemini-2.5-flash-image` | 0.30 | 30.00 |

> 資料來源：<https://ai.google.dev/gemini-api/docs/pricing>（2026-04-20 查）。Output 單價約是 Input 的 120 倍，實務上費用浮動幾乎都來自 Gemini 自己決定的輸出解析度。

**失敗情境**：

- `SafetyBlockedError`（安全過濾 / 回應無圖）：API 已回應，usage 存在 → 顯示 tokens 並加 ⚠️「可能已計 input token」
- `TimeoutError`（120 秒未回應）或其他 Exception：無 usage → 顯示「無法估算」

計算公式、每次費用不同的原因、失敗計費的不確定性說明，完整細節見 [`PRICE.md`](PRICE.md)。

---

## 輸出位置

每次點「🚀 開始批次」後，結果會寫入**啟動時所在目錄**底下的：

```
output/
└── banana-batch-YYYYMMDD-HHMMSS/
    ├── <stem1>.webp
    ├── <stem2>.webp
    └── ...
output/banana-batch-YYYYMMDD-HHMMSS.zip   # 同名 zip，UI 下載鍵指向這份
```

對應 `app.py:309` 的 `out_dir = Path("output") / ...`（相對路徑），所以**請固定 `cd` 到專案根目錄再啟動**（見下方「安裝與啟動」），否則 `output/` 會建在當下的工作目錄，不會在專案內。

資料夾不存在會自動建立（`app.py:310`，`mkdir(parents=True, exist_ok=True)`），對方第一次跑也不會錯。`output/` 已加入 `.gitignore`，不會被版控帶過去。

---

## 環境需求

- Python 3.10+
- 系統指令（選用）：`cwebp`（`brew install webp`）— 沒裝會退回 Pillow 壓縮
- Gemini API key — 到 https://aistudio.google.com/apikey 申請（免費額度可用）

### 第一次設定 API KEY

```bash
cp .env.example .env       # 從模板建你自己的 .env
# 編輯 .env 把 GEMINI_API_KEY= 後面填入你申請到的 key
```

`.env` 已被 `.gitignore` 排除，**不會被 commit 進 git**，可放心填入個人 key。

### 進階：跨專案共用 key

也可以把 key 放在 `~/.config/gemini/.env`（個人路徑），所有用到 Gemini 的專案都會自動讀到。
載入順序（`core.py:25-26`）：專案 `.env` → 家目錄 `.env`（後者覆蓋前者）。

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
