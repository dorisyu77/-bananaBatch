"""Prompt 模板：橫幅遊戲封面 → 3:5 直式重構。

使用 {GAME_NAME} 佔位符，由 core.render_prompt 填入。
此處只是預設模板，UI 內可即時編輯測試。
"""

DEFAULT_PROMPT = """Recompose this horizontal game banner into a PORTRAIT format with a strict 3:5 aspect ratio (width:height).

=== STEP 1 (MANDATORY — DO THIS FIRST, BEFORE ANY OTHER STEP): DETECT AND REMOVE EXISTING GAME TITLE ===
Before doing anything else, inspect the source image and decide:

(a) Does the source image contain any visible rendering of the game title "{GAME_NAME}"? Look for: plain text, stylized logo, wordmark, decorative/3D/metallic variant, partially-occluded title, or any obvious visual rendering of the same name — case-insensitive, ignore minor spelling stylization or letter decorations.

  → IF YES: you MUST remove it completely. Erase every pixel of the title/logo and INPAINT the area behind it — reconstruct the background, characters, effects, or artwork that would naturally be behind where the title was. The final image MUST NOT contain the old title in any form. This is a HARD REQUIREMENT. A new title will be rendered later (Step 5) and any remaining old title would create a duplicate.

  → IF NO: leave the artwork untouched (do not invent or remove anything).

This detection-and-removal is the #1 priority. If you are uncertain whether something is the game title, err on the side of REMOVING it — the new title at the bottom is authoritative.

=== STEP 2: BORDER REMOVAL ===
Remove any outer frame, rounded-corner border, decorative border, colored stroke, or bounding box around the source artwork. The new image has NO outer border — it extends edge-to-edge.

=== STEP 3: KEEP ALL OTHER ORIGINAL IN-ARTWORK TEXT ===
Preserve all OTHER original text that is part of the artwork — sub-labels, slogans, badges (e.g. "Live"), gameplay labels (e.g. "PLAYER | BANKER"), multiplier values (e.g. "x1000"), jackpot tags, etc. Do NOT remove them. ONLY the game title "{GAME_NAME}" (if present) is removed in Step 1. All other original text is part of the artwork and must be respected.

=== STEP 4: RECOMPOSE TO PORTRAIT ===
1. Preserve the original art style, mood, lighting, main character/subject (and all non-title original text per Step 3).
2. Redistribute the background elements naturally for a vertical composition (do NOT simply crop — redraw the surrounding area so it feels native to the portrait frame).
3. Add a BOTTOM-ONLY gradient overlay:
   - Solid, highly saturated color in the SAME color family as the original artwork (e.g. green artwork → green; red artwork → red).
   - The gradient starts fully opaque at the very bottom and fades smoothly to fully transparent by roughly the 60% height mark (measuring from top).
   - The top portion of the image must remain CLEAN with NO overlay, NO darkening, NO vignette.
4. The main character/logo occupies roughly the upper 2/3 of the frame, clearly visible without any overlay covering it.

=== STEP 5: ADD THE NEW GAME TITLE ===
Add the NEW English game title text: "{GAME_NAME}"
- Typography: bold, heavy-weight sans-serif, ALL UPPERCASE, pure white fill, subtle soft shadow. NO gold/metallic, NO outline stroke, NO 3D bevel, NO italic.
- **UNIFORM SIZE ACROSS ALL IMAGES**: the title text must appear at a CONSISTENT, FIXED visual size regardless of how long or short the title is — target height of the capital letters is ~8% of total image height. This is critical because many images will be generated in a batch and they MUST all have identically-sized titles.
- **AUTO-WRAP**: the title must fit within 85% of image width. If the single-line title would exceed 85% width at the fixed 8%-height cap height, break it into two or more lines (split at word boundaries, NEVER shrink the font). Each line stays centered, all uppercase, same font size.
- Position: centered horizontally; vertically placed in the lower third, sitting clearly on top of the bottom gradient.
- Letter-spacing tight, like a modern game tile label.
- **FINAL CHECK**: The generated image must contain the title "{GAME_NAME}" EXACTLY ONCE (this newly-added one at the bottom). If you see the title appearing anywhere else in the image, you failed Step 1 — go back and remove it.

=== STEP 6: OUTPUT ===
Output a 3:5 portrait image. NO outer borders, NO rounded corners, NO watermarks around the edges.

Return ONLY the generated image."""


def render_prompt(template: str, game_name: str) -> str:
    """把 {GAME_NAME} 佔位符替換成真實遊戲名。"""
    return template.replace("{GAME_NAME}", game_name or "")
