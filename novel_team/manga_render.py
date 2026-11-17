"""OpenAI の画像生成でコマ絵を作り、Pillow でページに組版してセリフを載せる。

画像生成モデルは日本語の文字描画が苦手なため、絵は文字なしで生成し、
セリフ・ナレーションは後から Pillow で描き込む。
"""
from __future__ import annotations

import base64
import io
import os
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

from models import MangaPage, Panel, StoryBible

IMAGE_MODEL = os.environ.get("OPENAI_IMAGE_MODEL", "gpt-image-1")

PAGE_W, PAGE_H = 1600, 2400
MARGIN = 70
GUTTER = 28
BORDER = 6

FONT_CANDIDATES = [
    "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "C:/Windows/Fonts/meiryob.ttc",
    "C:/Windows/Fonts/meiryo.ttc",
    "C:/Windows/Fonts/msgothic.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]


# ---------------------------------------------------------------- 画像生成


def build_panel_prompt(bible: StoryBible, panel: Panel) -> str:
    visuals = {c.name: c.visual for c in bible.characters if c.visual}
    char_lines = [
        f"- {name}: {visuals[name]}" for name in panel.characters if name in visuals
    ]
    parts = [
        "A single manga panel illustration.",
        f"Art style: {bible.art_style or 'Japanese manga, black and white ink, screentone shading'}.",
        f"Camera: {panel.shot}.",
        f"Scene: {panel.scene}",
    ]
    if char_lines:
        parts.append("Characters (keep their appearance exactly as described):\n" + "\n".join(char_lines))
    parts.append(
        "Do NOT draw any text, letters, captions, speech bubbles, sound effects or panel borders."
    )
    return "\n".join(parts)


def _size_for(w: int, h: int) -> str:
    ratio = w / h
    if ratio > 1.2:
        return "1536x1024"
    if ratio < 0.83:
        return "1024x1536"
    return "1024x1024"


def generate_panel_image(client, prompt: str, size: str, quality: str) -> Image.Image:
    result = client.images.generate(
        model=IMAGE_MODEL,
        prompt=prompt,
        size=size,
        quality=quality,
        n=1,
    )
    data = result.data[0]
    if getattr(data, "b64_json", None):
        raw = base64.b64decode(data.b64_json)
    else:  # URL で返すモデル向け
        import urllib.request

        with urllib.request.urlopen(data.url) as r:
            raw = r.read()
    return Image.open(io.BytesIO(raw)).convert("RGB")


def _placeholder(size: str, message: str) -> Image.Image:
    w, h = (int(x) for x in size.split("x"))
    img = Image.new("RGB", (w, h), (215, 215, 215))
    ImageDraw.Draw(img).text((20, 20), message[:200], fill=(80, 80, 80))
    return img


# ---------------------------------------------------------------- レイアウト


def layout_cells(n: int) -> list[tuple[int, int, int, int]]:
    """コマの (x, y, w, h) を読む順で返す。日本式に右上から読む。"""
    if n <= 0:
        return []
    rows: list[int]
    if n == 1:
        rows = [1]
    elif n == 2:
        rows = [1, 1]
    elif n == 3:
        rows = [1, 1, 1]
    elif n == 4:
        rows = [1, 2, 1]
    elif n == 5:
        rows = [1, 2, 2]
    else:
        rows = [2] * (n // 2) + ([1] if n % 2 else [])

    inner_w = PAGE_W - 2 * MARGIN
    inner_h = PAGE_H - 2 * MARGIN
    row_h = (inner_h - GUTTER * (len(rows) - 1)) // len(rows)
    cells = []
    for r, cols in enumerate(rows):
        y = MARGIN + r * (row_h + GUTTER)
        col_w = (inner_w - GUTTER * (cols - 1)) // cols
        for c in range(cols):
            # 右から左へ
            x = PAGE_W - MARGIN - (c + 1) * col_w - c * GUTTER
            cells.append((x, y, col_w, row_h))
    return cells


def _cover(img: Image.Image, w: int, h: int) -> Image.Image:
    scale = max(w / img.width, h / img.height)
    resized = img.resize((int(img.width * scale) + 1, int(img.height * scale) + 1), Image.LANCZOS)
    left = (resized.width - w) // 2
    top = (resized.height - h) // 2
    return resized.crop((left, top, left + w, top + h))


# ---------------------------------------------------------------- 文字


def load_font(path: Optional[str], size: int) -> ImageFont.ImageFont:
    for p in ([path] if path else []) + FONT_CANDIDATES:
        if p and os.path.exists(p):
            return ImageFont.truetype(p, size)
    print("警告: 日本語フォントが見つかりません。--font でフォントファイルを指定してください。")
    return ImageFont.load_default()


def _wrap(text: str, font, max_w: int, draw: ImageDraw.ImageDraw) -> list[str]:
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        if draw.textlength(cur + ch, font=font) > max_w and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def _draw_box(
    draw: ImageDraw.ImageDraw,
    text: str,
    font,
    anchor_xy: tuple[int, int],
    max_w: int,
    align: str,
    bubble: bool,
) -> None:
    pad = 18
    lines = _wrap(text, font, max_w - 2 * pad, draw)
    line_h = int(font.size * 1.3) if hasattr(font, "size") else 16
    tw = max((int(draw.textlength(l, font=font)) for l in lines), default=0)
    bw, bh = tw + 2 * pad, line_h * len(lines) + 2 * pad
    x, y = anchor_xy
    if align == "right":
        x -= bw
    if bubble:
        draw.rounded_rectangle([x, y, x + bw, y + bh], radius=min(40, bh // 2), fill="white", outline="black", width=4)
    else:
        draw.rectangle([x, y, x + bw, y + bh], fill="white", outline="black", width=3)
    for i, line in enumerate(lines):
        draw.text((x + pad, y + pad + i * line_h), line, font=font, fill="black")


def draw_text_on_panel(img: Image.Image, panel: Panel, font, small_font) -> None:
    draw = ImageDraw.Draw(img)
    w, h = img.size
    max_w = int(w * 0.55)
    m = 22
    if panel.narration:
        _draw_box(draw, panel.narration, small_font, (m, m), max_w, "left", bubble=False)
    for i, d in enumerate(panel.dialogues[:3]):
        if i == 0:
            _draw_box(draw, d.text, font, (w - m, m), max_w, "right", bubble=True)
        elif i == 1:
            y = h - m - int(font.size * 1.3) * 3 - 36
            _draw_box(draw, d.text, font, (m, max(m, y)), max_w, "left", bubble=True)
        else:
            _draw_box(draw, d.text, font, (w - m, h // 2), max_w, "right", bubble=True)


# ---------------------------------------------------------------- メイン処理


def render_page(
    bible: StoryBible,
    page: MangaPage,
    out_dir: str,
    openai_client,
    quality: str = "medium",
    font_path: Optional[str] = None,
) -> str:
    os.makedirs(out_dir, exist_ok=True)
    cells = layout_cells(len(page.panels))
    sheet = Image.new("RGB", (PAGE_W, PAGE_H), "white")
    font = load_font(font_path, 40)
    small_font = load_font(font_path, 32)

    for idx, (panel, (x, y, w, h)) in enumerate(zip(page.panels, cells), start=1):
        raw_path = os.path.join(out_dir, f"page{page.number:02d}_panel{idx}.png")
        size = _size_for(w, h)
        if os.path.exists(raw_path):
            art = Image.open(raw_path).convert("RGB")
        else:
            print(f"    コマ{idx}/{len(page.panels)} を生成中... ({size})")
            try:
                art = generate_panel_image(
                    openai_client, build_panel_prompt(bible, panel), size, quality
                )
                art.save(raw_path)
            except Exception as e:  # 安全フィルタ等で失敗しても他のコマは続ける
                print(f"    ! コマ{idx} の生成に失敗しました: {e}")
                art = _placeholder(size, f"panel {idx}: generation failed")
        panel.image_path = raw_path

        cell = _cover(art, w, h)
        draw_text_on_panel(cell, panel, font, small_font)
        sheet.paste(cell, (x, y))
        ImageDraw.Draw(sheet).rectangle(
            [x - BORDER // 2, y - BORDER // 2, x + w + BORDER // 2, y + h + BORDER // 2],
            outline="black",
            width=BORDER,
        )

    page_path = os.path.join(out_dir, f"page{page.number:02d}.png")
    sheet.save(page_path)
    page.image_path = page_path
    return page_path
