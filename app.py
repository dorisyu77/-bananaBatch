"""Gradio 批次處理 UI。

用途：上傳對照表 + 多張橫幅圖，一次跑完所有 Nano Banana 生成，產出 ZIP。
單張 timeout 自動重試 1 次仍失敗則跳過，整批不中斷。

啟動：
    cd banana-batch
    pip install -r requirements.txt
    python app.py
    → 瀏覽器開啟 http://127.0.0.1:7860
"""

from __future__ import annotations

import traceback
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import gradio as gr
from PIL import Image

from core import (
    MODEL_CHOICES,
    OUTPUT_SIZE,
    GameMapping,
    GeminiClient,
    SafetyBlockedError,
    build_output_filename,
    estimate_cost_usd,
    save_as_webp_cwebp,
)
from prompts import DEFAULT_PROMPT, render_prompt
from title_overlay import overlay_title


# ---- 批次設定 ----
BATCH_SIZE_DEFAULT = 50
BATCH_SIZE_MAX = 500
RETRY_PER_IMAGE = 1  # TimeoutError 後重試次數


# ---- 狀態（單進程、單使用者，故用模組級變數即可）----
_mapping: GameMapping | None = None
_client: GeminiClient | None = None


def load_mapping(file_obj) -> str:
    """使用者上傳 xlsx / csv 對照表後呼叫。"""
    global _mapping
    if file_obj is None:
        _mapping = None
        return "尚未載入對照表。"

    path = Path(file_obj.name)
    try:
        if path.suffix.lower() in {".xlsx", ".xlsm"}:
            _mapping = GameMapping.from_xlsx(path)
        elif path.suffix.lower() == ".csv":
            _mapping = GameMapping.from_csv(path)
        else:
            return f"❌ 不支援的格式：{path.suffix}（請用 .xlsx 或 .csv）"
        return f"✅ 已載入 {len(_mapping.data)} 筆對照。範例：{list(_mapping.data.items())[:3]}"
    except Exception as e:
        return f"❌ 載入失敗：{e}"


def get_client() -> GeminiClient:
    global _client
    if _client is None:
        _client = GeminiClient()
    return _client


@dataclass
class ItemResult:
    """單張處理結果。"""

    src_name: str
    game_name: str
    success: bool
    out_path: Path | None = None
    error: str | None = None
    attempts: int = 1
    usage: object | None = None  # 成功或 SafetyBlocked 時可能有 usage_metadata


def _accumulate_tokens(results: list[ItemResult]) -> tuple[int, int]:
    """加總所有 result.usage 的 input/output tokens（None 視為 0）。"""
    p = c = 0
    for r in results:
        if r.usage is None:
            continue
        p += getattr(r.usage, "prompt_token_count", 0) or 0
        c += getattr(r.usage, "candidates_token_count", 0) or 0
    return p, c


def _format_summary_md(
    results: list[ItemResult],
    model_id: str,
    out_dir: Path,
    zip_path: Path | None,
) -> str:
    """總結 markdown：成功/失敗數、累計費用、失敗清單。"""
    total = len(results)
    succ = sum(1 for r in results if r.success)
    fail = total - succ

    p_tokens, c_tokens = _accumulate_tokens(results)
    price = None
    # 用一個 lightweight 物件騙過 estimate_cost_usd（它讀 attribute）
    if p_tokens or c_tokens:
        class _U:
            prompt_token_count = p_tokens
            candidates_token_count = c_tokens
        price = estimate_cost_usd(model_id, _U())

    lines = [
        f"## ✅ 完成 {succ}/{total}（失敗 {fail}）",
        "",
        f"- 模型：`{model_id}`",
        f"- 累計 tokens：input {p_tokens}　output {c_tokens}",
        f"- 估算費用：**{f'${price:.4f} USD' if price is not None else '（未知模型）'}**",
        f"- 輸出資料夾：`{out_dir}`",
    ]
    if zip_path:
        lines.append(f"- ZIP：`{zip_path}`")

    if fail:
        lines += ["", "### ❌ 失敗清單"]
        lines.append("| 檔名 | GAME_NAME | 嘗試 | 錯誤 |")
        lines.append("|---|---|---|---|")
        for r in results:
            if not r.success:
                err_short = (r.error or "").splitlines()[0][:120]
                lines.append(
                    f"| `{r.src_name}` | `{r.game_name or '-'}` | {r.attempts} | {err_short} |"
                )
        lines.append("")
        lines.append("（失敗若為 timeout，已自動重試 1 次仍失敗才放棄；input token 可能已被計費。）")

    return "\n".join(lines)


def _process_one(
    client: GeminiClient,
    src_path: Path,
    game_name: str,
    prompt_template: str,
    model_id: str,
    webp_quality: int,
    out_dir: Path,
) -> ItemResult:
    """單張處理：失敗不丟例外，回 ItemResult。"""
    if not game_name:
        return ItemResult(
            src_name=src_path.name,
            game_name="",
            success=False,
            error="對照表查無 GAME_NAME",
            attempts=0,
        )

    final_prompt = render_prompt(prompt_template, game_name)
    last_err: Exception | None = None

    for attempt in range(1, RETRY_PER_IMAGE + 2):  # 1..(RETRY+1)
        try:
            source_img = Image.open(src_path)
            result = client.generate_image(source_img, final_prompt, model=model_id)
            final_image = result.image
            if final_image.size != OUTPUT_SIZE:
                final_image = final_image.resize(OUTPUT_SIZE, Image.Resampling.LANCZOS)
            final_image = overlay_title(final_image, game_name)
            out_name = build_output_filename(src_path.name)
            out_path = out_dir / out_name
            save_as_webp_cwebp(
                final_image, out_path, quality=webp_quality, resize_to=None
            )
            return ItemResult(
                src_name=src_path.name,
                game_name=game_name,
                success=True,
                out_path=out_path,
                attempts=attempt,
                usage=result.usage,
            )

        except TimeoutError as e:
            # 唯一會重試的錯誤
            last_err = e
            if attempt < RETRY_PER_IMAGE + 1:
                continue
            return ItemResult(
                src_name=src_path.name,
                game_name=game_name,
                success=False,
                error=f"TimeoutError（重試 {RETRY_PER_IMAGE} 次仍失敗）：{e}",
                attempts=attempt,
            )

        except SafetyBlockedError as e:
            # 不重試（prompt/圖片本質問題）
            return ItemResult(
                src_name=src_path.name,
                game_name=game_name,
                success=False,
                error=f"SafetyBlocked：{e}",
                attempts=attempt,
                usage=getattr(e, "usage", None),
            )

        except Exception as e:
            return ItemResult(
                src_name=src_path.name,
                game_name=game_name,
                success=False,
                error=f"{type(e).__name__}：{e}",
                attempts=attempt,
            )

    # 不應走到這裡，保險用
    return ItemResult(
        src_name=src_path.name,
        game_name=game_name,
        success=False,
        error=f"未預期路徑：{last_err}",
        attempts=RETRY_PER_IMAGE + 1,
    )


def _make_zip(out_dir: Path) -> Path | None:
    """把 out_dir 下所有 webp 打包成同名 zip，回傳 zip 路徑（無檔則 None）。"""
    webps = sorted(out_dir.glob("*.webp"))
    if not webps:
        return None
    zip_path = out_dir.with_suffix(".zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in webps:
            zf.write(p, arcname=p.name)
    return zip_path


def _live_status_md(
    done: int,
    total: int,
    results: list[ItemResult],
    model_id: str,
    current_name: str | None = None,
) -> str:
    """逐張處理時的即時狀態。包含單張費用 + 累計費用。"""
    succ = sum(1 for r in results if r.success)
    fail = sum(1 for r in results if not r.success)

    total_cost = 0.0
    for r in results:
        c = estimate_cost_usd(model_id, r.usage)
        if c is not None:
            total_cost += c

    lines = [
        f"### 進度 {done}/{total}　成功 {succ}　失敗 {fail}　累計 ${total_cost:.4f}"
    ]
    if current_name:
        lines.append(f"\n處理中：`{current_name}`")
    if results:
        lines.append("\n最近結果：")
        for r in results[-5:]:
            mark = "✅" if r.success else "❌"
            cost = estimate_cost_usd(model_id, r.usage)
            cost_str = f" `${cost:.4f}`" if cost is not None else ""
            attempt_note = f" [試 {r.attempts}]" if r.attempts > 1 else ""
            note = "" if r.success else f"（{(r.error or '').splitlines()[0][:60]}）"
            lines.append(f"- {mark} `{r.src_name}`{attempt_note}{cost_str} {note}")
    return "\n".join(lines)


def batch_generate(
    source_files,
    prompt_template: str,
    model_label: str,
    webp_quality: int,
    batch_limit: int,
    progress=gr.Progress(),
):
    """批次主 handler（generator）：逐張 yield (status_md, summary_md, zip_path)。"""
    # ---- 前置驗證 ----
    if _mapping is None:
        yield "❌ 請先上傳對照表（左上角 ①）。", "", None
        return

    if not source_files:
        yield "❌ 請上傳至少一張來源圖。", "", None
        return

    paths = [Path(f.name) for f in source_files]
    n = len(paths)
    if n > batch_limit:
        yield (
            f"❌ 一次最多 {batch_limit} 張（目前 {n} 張）。請降低數量或調高「單批張數上限」。",
            "",
            None,
        )
        return

    model_id = MODEL_CHOICES[model_label]

    # 預掃 GAME_NAME（查不到的仍會處理但記為失敗）
    game_names = [_mapping.lookup(p.name) or "" for p in paths]
    missing = [p.name for p, g in zip(paths, game_names) if not g]

    out_dir = Path("output") / f"banana-batch-{datetime.now():%Y%m%d-%H%M%S}"
    out_dir.mkdir(parents=True, exist_ok=True)

    # ---- 主迴圈 ----
    try:
        client = get_client()
    except Exception as e:
        yield f"❌ 無法初始化 Gemini Client：{e}", "", None
        return

    results: list[ItemResult] = []
    progress(0, desc=f"準備 {n} 張…")

    initial_warn = ""
    if missing:
        initial_warn = (
            f"\n\n⚠️ 對照表查無 GAME_NAME 的檔案（將標為失敗）：{', '.join(missing[:10])}"
            + (f" 等共 {len(missing)} 張" if len(missing) > 10 else "")
        )

    yield _live_status_md(0, n, results, model_id) + initial_warn, "", None

    for i, (src_path, game_name) in enumerate(zip(paths, game_names), start=1):
        progress(i / n, desc=f"處理中 {i}/{n}：{src_path.name}")
        yield (
            _live_status_md(i - 1, n, results, model_id, current_name=src_path.name)
            + initial_warn,
            "",
            None,
        )

        item = _process_one(
            client=client,
            src_path=src_path,
            game_name=game_name,
            prompt_template=prompt_template,
            model_id=model_id,
            webp_quality=webp_quality,
            out_dir=out_dir,
        )
        results.append(item)

        yield _live_status_md(i, n, results, model_id) + initial_warn, "", None

    # ---- 收尾：打包 + 總結 ----
    progress(1.0, desc="打包 ZIP…")
    zip_path = _make_zip(out_dir)
    summary = _format_summary_md(results, model_id, out_dir, zip_path)
    yield (
        _live_status_md(n, n, results, model_id) + initial_warn,
        summary,
        str(zip_path) if zip_path else None,
    )


# ---- UI ----
with gr.Blocks(title="Banana Batch — 批次處理") as demo:
    gr.Markdown(
        """
        # 🍌 Banana Batch — 批次處理

        對照表格式：欄位 `檔名`, `GAME_NAME`（.xlsx 或 .csv）。
        單張若 timeout 會自動重試 1 次；仍失敗則跳過，整批不中斷。
        """
    )

    with gr.Row():
        with gr.Column(scale=1):
            mapping_file = gr.File(
                label="① 遊戲名對照表 (.xlsx / .csv)", file_count="single"
            )
            mapping_status = gr.Markdown("尚未載入對照表。")

            sources = gr.File(
                label=f"② 來源橫幅圖（最多 {BATCH_SIZE_MAX} 張）",
                file_count="multiple",
                file_types=["image"],
            )

            model_label = gr.Radio(
                label="③ 模型",
                choices=list(MODEL_CHOICES.keys()),
                value=list(MODEL_CHOICES.keys())[0],
            )

            webp_quality = gr.Slider(
                label="④ webp 壓縮品質（cwebp -q）",
                minimum=50,
                maximum=95,
                value=80,
                step=5,
            )

            batch_limit = gr.Slider(
                label="⑤ 單批張數上限",
                minimum=10,
                maximum=BATCH_SIZE_MAX,
                value=BATCH_SIZE_DEFAULT,
                step=10,
            )

            prompt_box = gr.Textbox(
                label="⑥ Prompt 模板（{GAME_NAME} 會被替換）",
                value=DEFAULT_PROMPT,
                lines=12,
            )

            go = gr.Button("🚀 開始批次", variant="primary")

        with gr.Column(scale=1):
            live_status = gr.Markdown(label="即時進度")
            summary_md = gr.Markdown(label="總結")
            zip_download = gr.File(label="下載 ZIP")

    # 互動綁定
    mapping_file.change(load_mapping, inputs=mapping_file, outputs=mapping_status)
    go.click(
        batch_generate,
        inputs=[sources, prompt_box, model_label, webp_quality, batch_limit],
        outputs=[live_status, summary_md, zip_download],
    )


if __name__ == "__main__":
    demo.launch(server_name="127.0.0.1", server_port=7860, inbrowser=True)
