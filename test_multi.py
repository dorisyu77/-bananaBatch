"""多張驗證：跑 45/47/48 三張不同題材，確認 prompt 通用性。"""

import time
from pathlib import Path
from PIL import Image

from core import GeminiClient, GameMapping, save_as_webp_cwebp, build_output_filename
from prompts import DEFAULT_PROMPT, render_prompt

SOURCE_DIR = Path("/Users/dorisyu/Desktop/思考區")
MAPPING_XLSX = SOURCE_DIR / "圖片對照.xlsx"
OUTPUT_DIR = Path("/Users/dorisyu/Desktop/思考區/banana-batch/output_test")
MODEL = "gemini-3.1-flash-image-preview"
TEST_FILES = ["45.jpg", "47.jpg", "48.jpg"]

mapping = GameMapping.from_xlsx(MAPPING_XLSX)
client = GeminiClient()

results = []
for i, fname in enumerate(TEST_FILES, 1):
    src = SOURCE_DIR / fname
    game_name = mapping.lookup(fname)
    print(f"\n[{i}/{len(TEST_FILES)}] {fname} → {game_name}")

    t0 = time.time()
    try:
        result = client.generate_image(
            Image.open(src),
            render_prompt(DEFAULT_PROMPT, game_name),
            model=MODEL,
        )
        elapsed = time.time() - t0
        out_path = OUTPUT_DIR / build_output_filename(fname)
        save_as_webp_cwebp(result, out_path, quality=80)
        size_kb = out_path.stat().st_size / 1024
        print(f"  ✅ {elapsed:.1f}s, {size_kb:.1f}KB → {out_path.name}")
        results.append((fname, game_name, elapsed, size_kb, "OK"))
    except Exception as e:
        elapsed = time.time() - t0
        print(f"  ❌ {elapsed:.1f}s, FAIL: {e}")
        results.append((fname, game_name, elapsed, 0, f"FAIL: {e}"))

print("\n=== 摘要 ===")
for r in results:
    print(f"  {r[0]:12s} {r[1]:15s} {r[2]:6.1f}s  {r[3]:6.1f}KB  {r[4]}")
