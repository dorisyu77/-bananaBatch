"""Prompt 模板：橫幅遊戲封面 → 3:5 直式重構。

使用 {GAME_NAME} 佔位符，由 core.render_prompt 填入。
此處只是預設模板，UI 內可即時編輯測試。

尺寸敘述（300×500 等）與 core.OUTPUT_SIZE 須保持一致。
"""

DEFAULT_PROMPT = """Recompose this horizontal game banner into a PORTRAIT image of exactly 300px (width) × 500px (height) — a strict 3:5 aspect ratio. Follow every step in order.

⚠️ STEP 1 — DETECT & REMOVE THE EXISTING GAME TITLE (HIGHEST PRIORITY)
Before anything else, scan the source image for any visible rendering of the game title "{GAME_NAME}", including:

plain text, stylized logos, wordmarks
decorative / 3D / metallic / neon variants
partially-occluded or rotated titles
any visual form of the same name (case-insensitive; ignore minor letter stylization)

If found → REMOVE IT COMPLETELY.

Erase every pixel of the old title/logo.
Inpaint the area behind it: reconstruct background, characters, effects, or artwork that would naturally exist behind the removed title.
The final image MUST NOT contain the old title in any form.

If not found → leave the artwork untouched. Do not invent or delete anything.

When in doubt, REMOVE. A new authoritative title will be added in Step 5 — any leftover old title creates a duplicate and fails QA.


STEP 2 — REMOVE BORDERS
Strip away any outer frame, rounded corners, decorative edging, colored stroke, or bounding box. The new image is edge-to-edge with no border.

STEP 3 — PRESERVE ALL OTHER ORIGINAL TEXT
Keep every other piece of text that belongs to the artwork:

sub-labels, slogans, badges (e.g. "Live")
gameplay labels (e.g. "PLAYER | BANKER")
multiplier values (e.g. "x1000"), jackpot tags, etc.

Only the game title "{GAME_NAME}" is removed (Step 1). All other text stays intact.

STEP 4 — RECOMPOSE INTO PORTRAIT (300×500)

Preserve the original art style, mood, lighting, and main subject/character.
Do not simply crop. Redraw and redistribute background elements so the composition feels natively vertical.
Main subject / character / logo art occupies roughly the upper 2/3 of the frame, clearly visible, with no overlay covering it.
Add a bottom-only gradient overlay:

Solid, highly saturated color matching the artwork's dominant color family (green art → green, red art → red, blue art → blue, etc.).
Fully opaque at the bottom edge → fades to fully transparent by ~60% height (measured from the top).
The top portion stays clean: no darkening, no vignette, no overlay.




STEP 5 — ADD THE NEW GAME TITLE
Render the new English title: "{GAME_NAME}"
Typography (fixed across all outputs):

Bold, heavy-weight sans-serif
ALL UPPERCASE
Pure white fill, subtle soft shadow
Tight letter-spacing, modern game-tile feel
❌ NO gold/metallic, NO outline stroke, NO 3D bevel, NO italic

Uniform size rule (critical for batch consistency):

Capital letter height = ~8% of total image height (~40px at 500px tall)
This size is FIXED — do not scale up or down based on title length.

Auto-wrap rule:

Title must fit within 85% of image width (~255px max).
If a single line would exceed this at the fixed 8% cap height → wrap to two or more lines at word boundaries.
Never shrink the font. Each line stays centered, uppercase, same size.

Position:

Horizontally centered
Vertically placed in the lower third, clearly sitting on the bottom gradient

Final check: The title "{GAME_NAME}" must appear exactly once — the new one at the bottom. If it appears anywhere else, Step 1 failed; redo Step 1.

STEP 6 — OUTPUT

Exact dimensions: 300 × 500 pixels (3:5 portrait)
No outer borders, no rounded corners, no watermarks, no padding
Return only the generated image."""


def render_prompt(template: str, game_name: str) -> str:
    """把 {GAME_NAME} 佔位符替換成真實遊戲名。"""
    return template.replace("{GAME_NAME}", game_name or "")
