# 計費方式說明

本文件說明 Banana Batch 在 Gradio UI 上顯示的「本次費用估算」是怎麼算出來的、為什麼每次結果不同、以及失敗是否會被計費。

資料來源：<https://ai.google.dev/gemini-api/docs/pricing>（2026-04-20 查）。

## 1. 計算公式

```
費用(USD) = prompt_token_count  × input_price / 1,000,000
         + candidates_token_count × output_price / 1,000,000
```

- `prompt_token_count`、`candidates_token_count` 直接取自 Gemini 回應的 `response.usage_metadata`
- `input_price`、`output_price` 查表：見下方模型單價
- 實作位置：`core.py` 的 `estimate_cost_usd()` 與 `MODEL_PRICING` 常數

## 2. 模型單價（Standard tier，USD per 1M tokens）

| 模型 ID | UI 顯示名 | Input | Output |
|---|---|---:|---:|
| `gemini-3.1-flash-image-preview` | Nano Banana 2 (Flash 3.1) | $0.50 | $60.00 |
| `gemini-3-pro-image-preview` | Nano Banana Pro (Pro 3) | $2.00 | $120.00 |
| `gemini-2.5-flash-image` | Nano Banana (Flash 2.5) | $0.30 | $30.00 |

> 單次 1024×1024 圖片輸出 ≈ 1290 tokens。以 `gemini-2.5-flash-image` 為例：1290 × 30 / 1,000,000 ≈ $0.039／張（與 Google 官方公告數字吻合）。

### Batch tier（未實作）
Google 官方另有 Batch tier（約 50% 折扣）。目前 UI 與 `core.py` 只呼叫 Standard tier，**未**使用 Batch API，因此本表只列 Standard 價格。若之後改接 Batch API，需同步更新 `MODEL_PRICING`。

## 3. 為什麼每次費用都不同

即使送相同的來源圖、相同 prompt、相同模型，費用也會小幅變動。原因如下。

### 3.1 Input tokens 的變動來源
`prompt_token_count` = 文字 tokens + 來源圖片 tokens

- **文字**：`GAME_NAME` 或 prompt 模板任一字元改變都會影響 token 數
- **來源圖片**：Gemini 將輸入圖切成 tiles 計 token，**圖片解析度不同 → token 不同**（批次裡若橫幅尺寸不一致就會看到差異）

### 3.2 Output tokens 的變動來源（通常變動比較大）
`candidates_token_count` 對應 Gemini 產出的圖片 tokens。

`core.py:29-30` 已註記：

> Gemini 實際輸出尺寸未必精準，最終由 `save_as_webp_cwebp` 強制校正。

也就是即使相同輸入，Gemini 每次生成的原始解析度本來就會浮動（例如 1024×1024 vs 1024×768），tokens 自然不同。後端 `save_as_webp_cwebp` 的 resize 只影響最終 webp 檔，**不影響已計費的 output tokens**。

### 3.3 次要因素
- **生成的隨機性**：相同輸入，Gemini 每次產生的內容不同，token 編碼會微幅變化
- **模型切換**：Pro 3 比 Flash 3.1 貴約 2 倍以上，切模型差距就大

## 4. 失敗是否計費

**Google 官方 pricing 頁面未明確說明**。結合 SDK 行為與 `core.py` 三條錯誤路徑：

| 錯誤類型 | 位置 | API 有回應 | 能讀 usage | UI 顯示 |
|---|---|:-:|:-:|---|
| `SafetyBlockedError`（prompt 被擋 / 回應無圖） | `core.py:128` 定義，raise 於 207/214/226/239 | ✅ | ✅ | Tokens + ⚠️「可能已計 input token」 |
| `TimeoutError`（120 秒未回應） | `core.py:197` | ❌ | ❌ | 「無法估算，伺服器端可能已完成並計費」 |
| 其他 Exception（網路、認證等） | — | 視情況 | ❌ | 同 Timeout 處理 |

實務慣例是「伺服器收到並處理 → 至少計 input token」，但因官方未公開確認，UI 一律標示為「估算」並加警告。

## 5. 驗證方法

若想確認顯示的費用正確，建議至 [Google AI Studio Usage](https://aistudio.google.com/) 頁面，比對單次呼叫的 token 數與 UI 顯示的 `Input tokens` / `Output tokens` 是否一致。

若要進一步除錯：在 `core.py:GeminiClient.generate_image()` 的成功分支 `return` 前加 `print(response.usage_metadata)`，便可把完整 usage 結構印出來比對。

## 6. 後續如需更新

- **官方調價**：改 `core.py` 的 `MODEL_PRICING`，並更新本檔表格與查詢日期
- **新增模型**：在 `MODEL_PRICING` 與 `MODEL_CHOICES`（`core.py`）加一列，本檔表格同步
- **改用 Batch API**：新增一組 Batch 單價並於呼叫端區分 tier
