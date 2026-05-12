"""核心邏輯：對照表載入、Gemini 圖片生成、cwebp 壓縮。

UI (app.py) 與未來 CLI 批次工具共用此模組。

環境變數（從 ~/.config/gemini/.env 或專案內 .env 載入）：
- GEMINI_API_KEY：AI Studio 建立的 API key
- DEFAULT_MODEL：預設模型 ID（可選）
"""

from __future__ import annotations

import io
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from PIL import Image

# 依序嘗試載入：專案 .env → 使用者設定路徑。後者覆蓋前者。
load_dotenv(Path(__file__).parent / ".env", override=False)
load_dotenv(Path.home() / ".config" / "gemini" / ".env", override=True)


# Gemini 實際輸出尺寸未必精準，最終由 save_as_webp_cwebp 強制校正。
# 若調整此值，也需同步 prompts.py DEFAULT_PROMPT 中的尺寸敘述。
OUTPUT_SIZE: tuple[int, int] = (300, 500)


# ---- 模型選項 ----
MODEL_CHOICES = {
    "Nano Banana 2 (Flash 3.1, 便宜/快) - 推薦批次用": "gemini-3.1-flash-image-preview",
    "Nano Banana Pro (Pro 3, 最高品質, 貴/慢)": "gemini-3-pro-image-preview",
    "Nano Banana (Flash 2.5, 舊版, 免費層可用)": "gemini-2.5-flash-image",
}


# Standard tier 公告價（USD per 1M tokens），資料來源：
# https://ai.google.dev/gemini-api/docs/pricing（2026-04-20 查）
MODEL_PRICING: dict[str, dict[str, float]] = {
    "gemini-3.1-flash-image-preview": {"input": 0.50, "output": 60.00},
    "gemini-3-pro-image-preview":     {"input": 2.00, "output": 120.00},
    "gemini-2.5-flash-image":          {"input": 0.30, "output": 30.00},
}


@dataclass
class GenerationResult:
    """generate_image() 成功時的回傳。usage 取自 response.usage_metadata。"""

    image: Image.Image
    usage: object | None


def estimate_cost_usd(model: str, usage) -> float | None:
    """依 MODEL_PRICING 估算單次呼叫費用（USD）。

    未知模型或 usage 為 None 時回 None（呼叫端負責處理顯示）。
    """
    price = MODEL_PRICING.get(model)
    if price is None or usage is None:
        return None
    p = getattr(usage, "prompt_token_count", 0) or 0
    c = getattr(usage, "candidates_token_count", 0) or 0
    return (p * price["input"] + c * price["output"]) / 1_000_000


# ---- 對照表 ----
@dataclass
class GameMapping:
    """檔名 → GAME_NAME 對照表。"""

    data: dict[str, str]

    @classmethod
    def from_xlsx(cls, path: str | Path) -> "GameMapping":
        """從 xlsx 載入。預期欄位：檔名, GAME_NAME。"""
        import openpyxl

        wb = openpyxl.load_workbook(path, data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return cls(data={})

        header = [str(c).strip() if c else "" for c in rows[0]]
        try:
            name_idx = header.index("檔名")
            game_idx = header.index("GAME_NAME")
        except ValueError as e:
            raise ValueError(
                f"xlsx 欄位需包含「檔名」與「GAME_NAME」，目前只有：{header}"
            ) from e

        mapping: dict[str, str] = {}
        for row in rows[1:]:
            if not row or row[name_idx] is None:
                continue
            mapping[str(row[name_idx]).strip()] = str(row[game_idx] or "").strip()
        return cls(data=mapping)

    @classmethod
    def from_csv(cls, path: str | Path) -> "GameMapping":
        """從 CSV 載入（欄位同 xlsx）。"""
        import csv

        mapping: dict[str, str] = {}
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                name = (row.get("檔名") or "").strip()
                game = (row.get("GAME_NAME") or "").strip()
                if name:
                    mapping[name] = game
        return cls(data=mapping)

    def lookup(self, filename: str) -> Optional[str]:
        """以檔名查遊戲名，找不到回 None。比對時使用純檔名（去路徑）。"""
        key = Path(filename).name
        return self.data.get(key)


# ---- Gemini API 呼叫 ----
class SafetyBlockedError(RuntimeError):
    """Gemini 安全過濾擋下的情況。批次處理時建議記錄並跳過。

    usage 欄位攜帶 response.usage_metadata（若有），讓呼叫端能顯示
    「失敗但可能已計 input token」的估算。
    """

    def __init__(self, message: str, usage=None):
        super().__init__(message)
        self.usage = usage


class GeminiClient:
    """極簡包裝：針對圖生圖場景。"""

    # 單張 API call 的硬性超時（秒）。Gemini image model 正常 5-15s，
    # 超過此值視為 hang，丟 TimeoutError 讓批次可跳過或重試，避免永遠等待。
    DEFAULT_TIMEOUT_SECONDS = 120

    def __init__(
        self,
        api_key: Optional[str] = None,
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    ):
        from google import genai  # 延遲匯入，啟動快

        key = api_key or os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError(
                "找不到 GEMINI_API_KEY。\n"
                "  第一次使用?\n"
                "    1. 複製 .env.example 成 .env\n"
                "    2. 到 https://aistudio.google.com/apikey 申請 key\n"
                "    3. 把 key 貼進 .env 的 GEMINI_API_KEY= 後面\n"
                "  進階:也可以放在 ~/.config/gemini/.env(個人路徑,跨專案共用)"
            )
        self.client = genai.Client(api_key=key)
        self.timeout_seconds = timeout_seconds

    def generate_image(
        self,
        source_image: Image.Image,
        prompt: str,
        model: str = "gemini-3.1-flash-image-preview",
    ) -> GenerationResult:
        """輸入一張來源圖 + prompt，回傳 GenerationResult（圖片 + usage_metadata）。

        若 API call 超過 self.timeout_seconds 未回應，丟 TimeoutError。
        注意：底層 HTTP thread 無法強制終止，會在背景自然超時；
        但主流程能立刻推進，批次處理不會被單張卡死。
        """
        from google.genai import types

        buf = io.BytesIO()
        source_image.convert("RGB").save(buf, format="PNG")
        source_bytes = buf.getvalue()

        def _do_call():
            return self.client.models.generate_content(
                model=model,
                contents=[
                    types.Part.from_bytes(data=source_bytes, mime_type="image/png"),
                    prompt,
                ],
                config=types.GenerateContentConfig(
                    response_modalities=["IMAGE"],
                ),
            )

        with ThreadPoolExecutor(max_workers=1) as ex:
            future = ex.submit(_do_call)
            try:
                response = future.result(timeout=self.timeout_seconds)
            except FutureTimeoutError as e:
                raise TimeoutError(
                    f"Gemini API 超過 {self.timeout_seconds} 秒未回應（model={model}）。"
                    f"來源尺寸 {source_image.size}。建議：稍後重試或換模型。"
                ) from e

        usage = getattr(response, "usage_metadata", None)

        # 檢查是否被安全過濾擋下（prompt_feedback.block_reason / candidate.finish_reason）
        feedback = getattr(response, "prompt_feedback", None)
        if feedback and getattr(feedback, "block_reason", None):
            raise SafetyBlockedError(
                f"Prompt 被擋：{feedback.block_reason}。"
                f"safety_ratings={getattr(feedback, 'safety_ratings', None)}",
                usage=usage,
            )

        if not response.candidates:
            raise SafetyBlockedError(
                "回應無 candidates（通常為安全過濾）。"
                f"prompt_feedback={feedback}",
                usage=usage,
            )

        # 解析回應中的圖片 part
        for cand in response.candidates:
            finish_reason = getattr(cand, "finish_reason", None)
            content = getattr(cand, "content", None)
            parts = getattr(content, "parts", None) if content else None
            if not parts:
                raise SafetyBlockedError(
                    f"Candidate 無內容。finish_reason={finish_reason}，"
                    f"safety_ratings={getattr(cand, 'safety_ratings', None)}",
                    usage=usage,
                )
            for part in parts:
                inline = getattr(part, "inline_data", None)
                if inline and inline.data:
                    return GenerationResult(
                        image=Image.open(io.BytesIO(inline.data)),
                        usage=usage,
                    )

        raise SafetyBlockedError(
            "Gemini 回應中沒有圖片資料。完整回應：" + str(response),
            usage=usage,
        )


# ---- 輸出與壓縮 ----
def save_as_webp_cwebp(
    image: Image.Image,
    output_path: str | Path,
    quality: int = 80,
    resize_to: tuple[int, int] | None = None,
) -> Path:
    """用 cwebp 指令壓縮輸出為 webp（比 Pillow 壓縮率更好）。

    若 cwebp 不存在則退回 Pillow。
    resize_to=(w, h) 時強制縮放到指定尺寸（LANCZOS），None 保持原尺寸。
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if resize_to is not None and image.size != resize_to:
        image = image.resize(resize_to, Image.Resampling.LANCZOS)

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = Path(tmp.name)
        image.convert("RGB").save(tmp_path, format="PNG")

    try:
        result = subprocess.run(
            ["cwebp", "-q", str(quality), "-m", "6", str(tmp_path), "-o", str(output_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(f"cwebp 失敗：{result.stderr}")
    except FileNotFoundError:
        # cwebp 沒裝 → Pillow 備援
        image.convert("RGB").save(output_path, format="WEBP", quality=quality, method=6)
    finally:
        tmp_path.unlink(missing_ok=True)

    return output_path


def build_output_filename(source_filename: str) -> str:
    """12259.png → 12259.webp"""
    return f"{Path(source_filename).stem}.webp"
