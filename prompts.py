"""Prompt 模板：橫幅遊戲封面 → 3:5 直式重構。

雙模式設計（在 prompt 裡先判型再分流）：
  - BANNER：滿版、全不透明、有外加邊框 → 移除舊標題+邊框，重構構圖
  - LOGO：有透明背景或非矩形輪廓的徽章/logo → 整體保留，僅延伸背景

使用 {GAME_NAME} 佔位符，由 core.render_prompt 填入。
此處只是預設模板，UI 內可即時編輯測試。

尺寸敘述（300×500 等）與 core.OUTPUT_SIZE 須保持一致。
"""

DEFAULT_PROMPT = """Recompose this game asset into a PORTRAIT image of exactly 300px (width) × 500px (height) — a strict 3:5 aspect ratio. Follow STEP 0 first to decide the flow, then run the corresponding steps.

⚠️ STEP 0 — DETECT SOURCE TYPE (HIGHEST PRIORITY)

Examine the source image and choose ONE flow:

(A) BANNER FLOW — if ALL of:
  - Image is fully opaque (no transparent pixels)
  - Content fills the canvas edge-to-edge (photographic/illustrated banner)
  - There is a thin rectangular outer border, rounded corners, or decorative stroke applied as a wrapper

(B) LOGO FLOW — if ANY of:
  - The image has transparent regions / alpha channel
  - The artwork has a non-rectangular silhouette (octagonal, circular, shield, hexagonal, etc.)
  - The visible artwork is a contained badge/logo where the frame is INTEGRAL to the design (not a wrapper around something else)

Pick exactly one. When in doubt: if you see transparent corners or the visual asset clearly does not occupy the full rectangle, treat it as LOGO.

═══════════════════════════════════════════════════════════════
BANNER FLOW (only run if STEP 0 chose BANNER)
═══════════════════════════════════════════════════════════════

STEP B1 — DETECT & REMOVE THE EXISTING GAME TITLE
Scan for any visible rendering of the game title "{GAME_NAME}", including:
  - plain text, stylized logos, wordmarks
  - decorative / 3D / metallic / neon variants
  - partially-occluded or rotated titles
  - any visual form of the same name (case-insensitive; ignore minor letter stylization)

If found → REMOVE IT COMPLETELY. Erase every pixel of the old title/logo. Inpaint the area behind it: reconstruct background, characters, effects, or artwork that would naturally exist behind the removed title. The final image MUST NOT contain the old title in any form.

If not found → leave the artwork untouched.

When in doubt, REMOVE. A new authoritative title will be added in the COMMON STEP — any leftover old title creates a duplicate and fails QA.

STEP B2 — REMOVE BORDERS
Strip away any outer frame, rounded corners, decorative edging, colored stroke, or bounding box. The new image is edge-to-edge with no border.

STEP B3 — HANDLE OTHER ORIGINAL TEXT (CLEANLINESS FIRST)
For all other text elements in the artwork besides the game title:
  - Highly prominent multiplier values (e.g. "x1000", "x500", large eye-catching numbers)
  - Sub-labels, slogans, badges (e.g. "Live", "HOT", "NEW")
  - Gameplay labels (e.g. "PLAYER | BANKER")
  - Jackpot tags and other auxiliary text

Decision principle:
  - If keeping these elements would make the portrait composition look cluttered, unclean,
    or distract from the main visual → REMOVE THEM ALL, and inpaint behind them so the
    background looks natural and complete.
  - Apply an "all-or-nothing" rule: either keep everything or remove everything. Do NOT
    keep only some elements — partial retention creates visual imbalance.
  - Cleanliness takes priority over information completeness — when in doubt, REMOVE.

Whether kept or removed, any erased area must be properly inpainted so no artefacts,
seams, or empty patches remain.

STEP B4 — RECOMPOSE INTO PORTRAIT (300×500)
- Preserve the original art style, mood, lighting, and main subject/character.
- Do NOT simply crop. Redraw and redistribute background elements so the composition feels natively vertical.
- Main subject / character / logo art occupies roughly the upper 2/3 of the frame, clearly visible, with no overlay covering it.
- Add a bottom-only gradient overlay (see COMMON STEP C1).

Then jump to COMMON STEPS C1, C2, C3.

═══════════════════════════════════════════════════════════════
LOGO FLOW (only run if STEP 0 chose LOGO)
═══════════════════════════════════════════════════════════════

STEP L1 — PRESERVE THE LOGO COMPLETELY
The logo IS the main visual identity. Do NOT remove any element of it. Keep intact:
  - the decorative frame (octagonal, circular, shield, etc.) — this is part of the design
  - all stylized title text inside the logo, EVEN IF it spells "{GAME_NAME}". The original wordmark is part of the logo's identity and must remain.
  - decorative numerals or symbols (e.g. a stylized "3", roman numerals "VII", chapter/season marks) — these are intrinsic and must remain.
  - flames, glows, gems, ribbons, embellishments, sub-labels — all stay.

Place the original logo centered horizontally, in the upper ~60% of the new 300×500 canvas. Scale the logo proportionally (no cropping, no distortion) so it occupies a comfortable, dominant portion of that upper region with breathing room around it.

STEP L2 — EXTEND THE BACKGROUND IN THE LOGO'S DOMINANT COLOR
- Identify the dominant color family of the logo (e.g., flame orange/red, royal blue, jade green, deep purple).
- Paint a coherent, non-distracting background that extends across the FULL 300×500 canvas (behind and around the logo):
  • smooth gradient, soft glow, or thematic atmosphere consistent with the logo's palette
  • blends seamlessly with the logo's outer edges (no harsh seam, no visible cutout outline)
  • NO new characters, NO new objects, NO new text/numbers, NO competing patterns
- The goal: it should look like the logo was always meant to live on this background.

Then jump to COMMON STEPS C1, C2, C3.

═══════════════════════════════════════════════════════════════
COMMON STEPS (run for both flows after their main steps)
═══════════════════════════════════════════════════════════════

STEP C1 — BOTTOM GRADIENT OVERLAY

Apply a smooth alpha gradient over the LOWER portion of the canvas. Picture
window glass with mist that thickens from clear at mid-height to fully opaque
at the bottom edge.

Spec (alpha values along the vertical axis from top → bottom):
  - y = 40% from top  → alpha 0.00 (fully transparent, artwork shows through)
  - y = 60% from top  → alpha 0.35 (subtle tint)
  - y = 80% from top  → alpha 0.75 (strong tint, artwork barely visible)
  - y = 100% (bottom) → alpha 1.00 (fully opaque at the very bottom edge)

Transitions between these stops are LINEAR and SMOOTH. Any horizontal line
through the gradient region must show a different alpha than the line one
pixel above or below it. There must be NO horizontal seam where the gradient
switches abruptly to a flat color.

Color: a single hue from the artwork's dominant color family — green art →
green, red/orange art → red/orange, blue art → blue. The hue does NOT change
across the gradient; only alpha varies.

❌ FORBIDDEN — common failure modes:
  - A flat opaque rectangle that starts at 60% with a hard top edge → HARD FAILURE
  - Vignette or radial darkening
  - Any darkening in the top 40% of the canvas
  - Multiple colors stacked; only ONE hue, only alpha varies

✅ THINK OF: car windshield fogging from the bottom, photographic fade-to-color,
   atmospheric haze rising from the floor.

STEP C2 — RESERVE THE BOTTOM AREA FOR A TITLE (DO NOT DRAW ANY TEXT)

Do NOT render any text, letters, numbers, or wordmarks in the lower 25% of the
canvas (the bottom 125 pixels of the 500 px height).

This area is reserved — a standardized white title will be added in
post-processing AFTER this image is returned. The bottom 25% must therefore
be left completely free of glyphs so the post-processor can overlay text
cleanly.

Leave that lower 25%:
  - filled with the bottom gradient overlay from STEP C1
  - completely free of glyphs, characters, logos, or decorative text
  - free of busy detail that could clash with white text overlaid later
  - no "{GAME_NAME}" text rendered anywhere in this region

Final check (BANNER flow): the title "{GAME_NAME}" must NOT appear anywhere
in the output image. If Step B1 left any old title pixels, redo Step B1.

Final check (LOGO flow): the original logo above may already contain stylized
text spelling "{GAME_NAME}" — that is intentional and stays inside the logo.
Just keep the lower 25% area clean (no additional title rendering there).

STEP C3 — OUTPUT
- Exact dimensions: 300 × 500 pixels (3:5 portrait)
- No outer borders, no rounded corners, no watermarks, no padding
- Return only the generated image."""


def render_prompt(template: str, game_name: str) -> str:
    """把 {GAME_NAME} 佔位符替換成真實遊戲名(強制全大寫)。

    為何 .upper():prompt 要求 ALL UPPERCASE(STEP C2),但若把 Title Case
    字串原樣丟給 Gemini,模型會以 pixel-accurate copy 心態保留原大小寫並對
    大/小寫套用不同字級/字型,違反 TITLE SIZING LAW。這裡 normalize 是
    確定性的 root cause fix(mapping 表本身保留原樣供 log/UI 顯示)。
    """
    return template.replace("{GAME_NAME}", (game_name or "").upper())
