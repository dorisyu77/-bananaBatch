"""Gradio 單張測試 UI（Phase 1）。

用途：用少量圖（1~10 張）調 prompt、驗證畫質、確認流程。
確認滿意後，再用同一個 core.py 寫 CLI 批次處理（Phase 2）。

啟動：
    cd banana-batch
    pip install -r requirements.txt
    python app.py
    → 瀏覽器開啟 http://127.0.0.1:7860
"""

from __future__ import annotations

import tempfile
import traceback
from pathlib import Path

import gradio as gr
from PIL import Image

from core import (
    MODEL_CHOICES,
    OUTPUT_SIZE,
    GameMapping,
    GeminiClient,
    build_output_filename,
    save_as_webp_cwebp,
)
from prompts import DEFAULT_PROMPT, render_prompt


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


def autofill_game_name(source_image_path) -> str:
    """使用者上傳來源圖後，依檔名查 GAME_NAME 自動填。"""
    if source_image_path is None or _mapping is None:
        return ""
    filename = Path(source_image_path).name
    return _mapping.lookup(filename) or ""


def get_client() -> GeminiClient:
    global _client
    if _client is None:
        _client = GeminiClient()
    return _client


def generate(
    source_image_path: str | None,
    game_name: str,
    prompt_template: str,
    model_label: str,
    webp_quality: int,
):
    """單張生成。回傳 (預覽圖, 下載檔案路徑, 狀態訊息, 最終 prompt)。"""
    if source_image_path is None:
        return None, None, "❌ 請先上傳來源圖", ""

    if not game_name.strip():
        return None, None, "❌ 遊戲名為空（可從對照表自動填，或手動輸入）", ""

    try:
        source_img = Image.open(source_image_path)
        final_prompt = render_prompt(prompt_template, game_name.strip())
        model_id = MODEL_CHOICES[model_label]

        client = get_client()
        result_img = client.generate_image(source_img, final_prompt, model=model_id)

        # 輸出為 webp
        out_name = build_output_filename(source_image_path)
        out_path = Path(tempfile.gettempdir()) / "banana-batch-preview" / out_name
        save_as_webp_cwebp(
            result_img, out_path, quality=webp_quality, resize_to=OUTPUT_SIZE
        )

        size_kb = out_path.stat().st_size / 1024
        status = (
            f"✅ 完成！模型：{model_id}\n"
            f"輸出：{out_path}\n"
            f"壓縮後大小：{size_kb:.1f} KB（webp quality={webp_quality}）"
        )
        # 傳檔案路徑給 result_image 才能讓預覽圖的下載按鈕沿用原檔名
        return str(out_path), str(out_path), status, final_prompt

    except Exception as e:
        return (
            None,
            None,
            f"❌ 失敗：{e}\n\n{traceback.format_exc()}",
            "",
        )


# ---- UI ----
with gr.Blocks(title="Banana Batch - 橫幅轉直式（Phase 1：單張測試）") as demo:
    gr.Markdown(
        """
        # 🍌 Banana Batch — Phase 1 單張測試
        用途：在跑大批次前，先用少量圖調 prompt、確認畫質。
        對照表格式：欄位 `檔名`, `GAME_NAME`（.xlsx 或 .csv）
        """
    )

    with gr.Row():
        with gr.Column(scale=1):
            mapping_file = gr.File(label="① 遊戲名對照表 (.xlsx / .csv)", file_count="single")
            mapping_status = gr.Markdown("尚未載入對照表。")

            source = gr.Image(label="② 來源橫幅圖", type="filepath", height=220)
            game_name = gr.Textbox(
                label="③ 遊戲英文名 (GAME_NAME)",
                placeholder="上傳圖後會嘗試從對照表自動填",
            )

            model_label = gr.Radio(
                label="④ 模型",
                choices=list(MODEL_CHOICES.keys()),
                value=list(MODEL_CHOICES.keys())[0],
            )

            webp_quality = gr.Slider(
                label="⑤ webp 壓縮品質（cwebp -q）",
                minimum=50,
                maximum=95,
                value=80,
                step=5,
            )

            prompt_box = gr.Textbox(
                label="⑥ Prompt 模板（{GAME_NAME} 會被替換）",
                value=DEFAULT_PROMPT,
                lines=12,
            )

            go = gr.Button("🚀 生成", variant="primary")

        with gr.Column(scale=1):
            result_image = gr.Image(label="生成結果", height=400)
            final_prompt = gr.Textbox(label="實際送出的 Prompt", lines=6, interactive=False)
            download = gr.File(label="下載 webp")
            status = gr.Markdown()

    # 互動綁定
    mapping_file.change(load_mapping, inputs=mapping_file, outputs=mapping_status)
    source.change(autofill_game_name, inputs=source, outputs=game_name)
    go.click(
        generate,
        inputs=[source, game_name, prompt_box, model_label, webp_quality],
        outputs=[result_image, download, status, final_prompt],
    )


if __name__ == "__main__":
    demo.launch(server_name="127.0.0.1", server_port=7860, inbrowser=True)
