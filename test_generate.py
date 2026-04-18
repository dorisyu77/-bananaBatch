"""真實生成端到端測試：45.jpg (BACCARAT) → webp。"""

from pathlib import Path
from PIL import Image

from core import GeminiClient, GameMapping, save_as_webp_cwebp, build_output_filename
from prompts import DEFAULT_PROMPT, render_prompt

SOURCE = Path("/Users/dorisyu/Desktop/思考區/45.jpg")
MAPPING_XLSX = Path("/Users/dorisyu/Desktop/思考區/圖片對照.xlsx")
OUTPUT_DIR = Path("/Users/dorisyu/Desktop/思考區/banana-batch/output_test")
MODEL = "gemini-3.1-flash-image-preview"

print(f"[1/4] 載入對照表：{MAPPING_XLSX}")
mapping = GameMapping.from_xlsx(MAPPING_XLSX)
game_name = mapping.lookup(SOURCE.name)
print(f"      {SOURCE.name} → GAME_NAME = {game_name!r}")
assert game_name, "對照表找不到"

print(f"[2/4] 呼叫 {MODEL} ...")
client = GeminiClient()
source_img = Image.open(SOURCE)
print(f"      原圖尺寸：{source_img.size}")

import time
t0 = time.time()
result = client.generate_image(source_img, render_prompt(DEFAULT_PROMPT, game_name), model=MODEL)
elapsed = time.time() - t0
print(f"      生成完成：{result.size}，耗時 {elapsed:.1f}s")

print(f"[3/4] 壓縮為 webp (cwebp q=80)...")
out_name = build_output_filename(SOURCE.name)
out_path = OUTPUT_DIR / out_name
save_as_webp_cwebp(result, out_path, quality=80)
print(f"      輸出：{out_path}")
print(f"      大小：{out_path.stat().st_size / 1024:.1f} KB")

print(f"[4/4] 成功。請打開 {out_path} 檢視畫質。")
