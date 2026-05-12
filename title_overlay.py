"""標題後處理疊字。

Gemini 生成的圖底部留白(STEP C1 漸層 + STEP C2 reserved),
此模組用 Pillow 在 300×500 圖底部疊上標準化的白色 Montserrat Black 標題。

設計決策:
- Gemini 對「pixel-level 字級一致性」做不到(diffusion model 沒有字體 metrics),
  所以把「畫字」從 prompt 移到 Python 後處理 → 100% 跨圖一致。
- Montserrat Black cap-height ≈ font_size × 0.715(經驗常數,Black weight 略矮於標準)。
- Wrap 邏輯與原 prompt 規格一致:寬度上限 255px(85% of 300px),word-by-word greedy。
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT_PATH = Path(__file__).parent / "assets" / "fonts" / "Montserrat-Black.ttf"

CANVAS_WIDTH = 300
CANVAS_HEIGHT = 500
CAP_HEIGHT_PX = 28
# 寬度上限 250(於 300 畫布兩側各留 25px padding),BACCARAT (8 字母) 在
# cap-height 28 時實測寬 ~239,單行裝得下並有舒適 padding。
MAX_LINE_WIDTH_PX = 250
# 安全寬度:無法 wrap 的單字(如 CASHOSAURUS 寬 330)超出此寬時自動縮字級。
# 270 在 300 畫布兩側留 15px padding,確保不會被 canvas 邊界裁切。
SAFE_LINE_WIDTH_PX = 270
# 自動縮字級時的下限,保留可讀性。
MIN_CAP_HEIGHT_PX = 18
BOTTOM_MARGIN_PX = 30
LINE_SPACING_RATIO = 1.35
# 實測 Montserrat Black:bbox("H") 高度約為 font_size × 0.70。
CAP_HEIGHT_RATIO = 0.70

SHADOW_OFFSET_Y = 2
SHADOW_ALPHA = 110
SHADOW_BLUR_RADIUS = 1.5


def _font_size_for_cap_height(cap_px: int) -> int:
    return round(cap_px / CAP_HEIGHT_RATIO)


def _wrap_lines(text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    """單詞為單位 greedy wrap;單詞超寬允許溢出(規格相容)。"""
    words = text.upper().split()
    if not words:
        return []
    lines: list[str] = []
    cur: list[str] = []
    for w in words:
        candidate = " ".join(cur + [w])
        if not cur or font.getlength(candidate) <= max_w:
            cur.append(w)
        else:
            lines.append(" ".join(cur))
            cur = [w]
    if cur:
        lines.append(" ".join(cur))
    return lines


def overlay_title(img: Image.Image, game_name: str) -> Image.Image:
    """在 300×500 圖底部疊上標準化標題,回傳新 RGB 圖。

    輸入圖必須是 300×500;若不是,caller 應先 resize。
    若 game_name 為空字串,不疊字直接回傳 RGB 副本。
    """
    base = img.convert("RGBA")
    if not game_name.strip():
        return base.convert("RGB")

    cap_h = CAP_HEIGHT_PX
    font_size = _font_size_for_cap_height(cap_h)
    font = ImageFont.truetype(str(FONT_PATH), font_size)
    lines = _wrap_lines(game_name, font, MAX_LINE_WIDTH_PX)
    if not lines:
        return base.convert("RGB")

    # Auto-fit:單字無法 wrap 時若超 SAFE_LINE_WIDTH_PX 就等比縮字級,
    # 避免被 canvas 邊界裁切(如 CASHOSAURUS 寬 330px)。
    max_w = max(font.getlength(line) for line in lines)
    if max_w > SAFE_LINE_WIDTH_PX:
        scale = SAFE_LINE_WIDTH_PX / max_w
        cap_h = max(MIN_CAP_HEIGHT_PX, round(cap_h * scale))
        font_size = _font_size_for_cap_height(cap_h)
        font = ImageFont.truetype(str(FONT_PATH), font_size)
        lines = _wrap_lines(game_name, font, MAX_LINE_WIDTH_PX)

    line_height = round(cap_h * LINE_SPACING_RATIO)
    block_h = line_height * len(lines)
    # cap-top 在 font_size 內的偏移:font.getbbox("A")[1] 給出 ascender→cap-top 的距離
    cap_top_offset = font.getbbox("A")[1]
    top_y = CANVAS_HEIGHT - BOTTOM_MARGIN_PX - block_h

    shadow_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    text_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    sdr = ImageDraw.Draw(shadow_layer)
    tdr = ImageDraw.Draw(text_layer)

    for i, line in enumerate(lines):
        w = font.getlength(line)
        x = round((CANVAS_WIDTH - w) / 2)
        y = top_y + i * line_height - cap_top_offset
        sdr.text((x, y + SHADOW_OFFSET_Y), line, font=font, fill=(0, 0, 0, SHADOW_ALPHA))
        tdr.text((x, y), line, font=font, fill=(255, 255, 255, 255))

    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=SHADOW_BLUR_RADIUS))
    out = Image.alpha_composite(base, shadow_layer)
    out = Image.alpha_composite(out, text_layer)
    return out.convert("RGB")
