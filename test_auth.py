"""最小驗證腳本：確認金鑰能呼叫 Gemini API。

用法：
    source .venv/bin/activate
    pip install google-genai python-dotenv
    python test_auth.py
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path.home() / ".config" / "gemini" / ".env")

key = os.getenv("GEMINI_API_KEY")
if not key:
    raise SystemExit("❌ 沒讀到 GEMINI_API_KEY")

print(f"✅ 讀到金鑰：{key[:6]}***{key[-4:]}（長度 {len(key)}，開頭 {key[:3]!r}）")
if not key.startswith("AIzaSy"):
    print("⚠️  警告：Gemini API key 標準格式為 AIzaSy 開頭，你這把不是。")

from google import genai

client = genai.Client(api_key=key)

print("\n測試 1：列出可用模型（最輕量的 API 呼叫）")
try:
    models = list(client.models.list())
    print(f"✅ 成功！你的專案可用 {len(models)} 個模型")
    image_models = [m for m in models if "image" in m.name.lower()]
    if image_models:
        print("   其中圖片相關模型：")
        for m in image_models[:5]:
            print(f"   - {m.name}")
    else:
        print("   ⚠️  未看到圖片模型，你的專案可能沒開通 Nano Banana 2 權限")
except Exception as e:
    print(f"❌ 失敗：{type(e).__name__}: {e}")
    print("\n→ 如果看到 API_KEY_INVALID / 401 / 403，就是金鑰不對")
    print("→ 請到 https://aistudio.google.com/apikey 重新建立（應為 AIzaSy 開頭）")
