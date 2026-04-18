# 優化建議

基於 2026-04-18 版程式碼的實際觀察。按「影響 × 緊迫性」排序。

每條都包含：**問題現況（附檔案:行號）→ 風險 → 建議做法**。

---

## 🔴 P0 — 功能缺口（沒這些就無法上 production）

### 1. Phase 2 CLI 批次處理尚未實作
- **現況**：`app.py` 只處理單張；`app.py:4` 的 docstring 寫明「Phase 2 未寫」
- **風險**：對照表 xlsx 在 `images/圖片對照.xlsx`，顯然是為了批次設計，但目前必須一張張用 UI 點
- **建議**：新增 `cli.py`
  ```
  python cli.py --mapping images/圖片對照.xlsx \
                --input-dir images/ \
                --output-dir output/ \
                --model gemini-3.1-flash-image-preview \
                --quality 80 \
                --workers 3
  ```
  - 用 `concurrent.futures.ThreadPoolExecutor` 做並行（Gemini API 允許 concurrent requests）
  - 失敗單張記 log、不中斷整批（catch `SafetyBlockedError` 與 `TimeoutError`）
  - 產生 `report.csv`：`檔名, 狀態, 錯誤訊息, 輸出路徑, 耗時, webp 大小`

### 2. 沒有重試機制
- **現況**：`core.py:149-157` 只有 timeout，沒有 retry
- **風險**：Gemini API 偶發 5xx、rate limit、網路 blip → 單張失敗就沒了
- **建議**：在 `generate_image` 外包一層 `tenacity.retry`（requirements 已間接裝）
  ```python
  @retry(stop=stop_after_attempt(3),
         wait=wait_exponential(min=2, max=30),
         retry=retry_if_exception_type((TimeoutError, ConnectionError)))
  ```
  **不要**重試 `SafetyBlockedError`（再試 N 次結果一樣）

### 3. 沒有 run metadata 紀錄
- **現況**：每次生成後，輸出只有 webp 檔，沒有「哪個 prompt、哪個模型、什麼時間」的紀錄
- **風險**：批次跑完 100 張後想 A/B 比較 prompt 版本？無從查起
- **建議**：每張圖旁邊存 `<stem>_3x5.json`
  ```json
  {
    "source": "12259.png",
    "game_name": "SUPER ACE",
    "model": "gemini-3.1-flash-image-preview",
    "prompt_hash": "sha256:abc...",
    "prompt_version": "v1",
    "timestamp": "2026-04-18T10:23:00+08:00",
    "duration_seconds": 8.3,
    "webp_size_kb": 78.5,
    "webp_quality": 80
  }
  ```

---

## 🟡 P1 — 穩定性（偶發會炸，production 前建議修）

### 4. `GeminiClient` 單例不是 thread-safe
- **現況**：`app.py:65-69` 用模組級 `_client` + 無鎖的 lazy init
- **風險**：Gradio 多使用者同時點「生成」→ race condition 可能建出多個 client（不會崩，但 API key 錯時錯誤訊息會交錯）
- **建議**：用 `threading.Lock` 包 init，或直接用 `functools.lru_cache` / `functools.cache`

### 5. `cwebp` subprocess 沒有 timeout
- **現況**：`core.py:209-214` 呼叫 `subprocess.run`，`timeout` 參數未設
- **風險**：`cwebp` 若 hang（極少見，但大圖 + `-m 6` 壓縮是可能的）→ 整個 UI 卡住
- **建議**：`subprocess.run(..., timeout=60)`，catch `TimeoutExpired` 退回 Pillow

### 6. API key 熱更新機制缺失
- **現況**：`_client` 初始化後不會重讀 `.env`
- **風險**：使用者更新 `GEMINI_API_KEY` 後，必須重啟整個 Gradio 才會生效
- **建議**：UI 上加「重新載入金鑰」按鈕 → `_client = None` + 重新 `get_client()`

### 7. SafetyBlockedError 訊息對使用者不友善
- **現況**：`core.py:162-185` 把 raw feedback 物件丟進錯誤訊息
- **風險**：使用者看到 `finish_reason=FinishReason.SAFETY, safety_ratings=[SafetyRating(...)]` 不知道怎麼修
- **建議**：翻譯常見原因（`SAFETY` / `RECITATION` / `OTHER`），並給出行動建議：「換一張圖、或簡化 prompt」

---

## 🟢 P2 — 可維護性（長期負債，有空再修）

### 8. `test_*.py` 是手寫腳本，不是 pytest
- **現況**：`test_auth.py`、`test_generate.py`、`test_multi.py` 都是獨立執行的小腳本
- **風險**：不能 `pytest` 一次跑、沒有斷言失敗訊息、不能整合 CI
- **建議**：改寫成 `pytest` 格式，放 `tests/` 目錄；有些應該用 `@pytest.mark.integration`（真的打 API）與 unit tests 分離

### 9. Prompt 沒有版本控制
- **現況**：`prompts.py:7 DEFAULT_PROMPT` 是單一字串，改了就覆蓋
- **風險**：調 prompt 時沒辦法比較「v1 vs v2 在同一批圖的差異」
- **建議**：`prompts/v1.txt`、`prompts/v2.txt` 分檔，UI 加版本選擇器；或至少加 `PROMPT_VERSION = "v1-20260418"` 常數

### 10. 沒有 `.env.example`
- **現況**：只有口頭註解（`core.py:5-7`）說明需要 `GEMINI_API_KEY`
- **風險**：新人 clone 下來要摸索
- **建議**：加 `.env.example`
  ```
  GEMINI_API_KEY=AIza...your_key_here
  # DEFAULT_MODEL=gemini-3.1-flash-image-preview  # 可選
  ```

### 11. `DEFAULT_MODEL` 環境變數宣告了但沒用
- **現況**：`core.py:7` docstring 提到 `DEFAULT_MODEL`，但全專案 grep 沒看到 `os.getenv("DEFAULT_MODEL")`
- **風險**：死 code / 文件謊言
- **建議**：要嘛實作（`MODEL_CHOICES` 的預設從環境變數讀），要嘛從 docstring 拿掉

---

## 🔵 P3 — 體驗與效能（nice-to-have）

### 12. Gradio UI 缺「一次拖多張」入口
- **現況**：`app.py:131` 用 `gr.Image(file_count="single")`
- **建議**：新增第二個 tab「批次」，用 `gr.File(file_count="multiple")`，呼叫同一個 `core.generate_image` 迴圈（等 P0 #1 CLI 做完後，UI 也能共用）

### 13. 生成結果沒有 side-by-side 原圖對照
- **現況**：只顯示生成後圖片
- **建議**：`gr.ImageSlider` 或左右並排，方便調 prompt 時直接比

### 14. cwebp 的 `-m 6` 是最慢但壓縮率最好的設定
- **現況**：`core.py:210` 寫死 `-m 6`
- **影響**：單張大圖可能多花 1-2 秒
- **建議**：批次時降到 `-m 4`（差別 < 5%，速度快一倍）；UI 保 `-m 6`

### 15. Timeout 硬寫 120 秒
- **現況**：`core.py:102 DEFAULT_TIMEOUT_SECONDS = 120`
- **建議**：Pro 3 模型比較慢，值得分模型設 timeout；或至少從環境變數讀

---

## 立刻能做、CP 值最高的三件事

如果只做 3 件，我會選：

1. **#10 `.env.example`** — 10 秒搞定，新人痛點
2. **#3 run metadata JSON** — 半小時搞定，為 prompt A/B 測試鋪路
3. **#2 retry 機制** — 一小時搞定，立刻讓批次可靠度上一個檔次

`#1 CLI 批次`值得單獨開一個 sprint，不是「順手做」的尺寸。
