"""オリジナルのミニマルポスター（作品を象徴するモチーフを円の中に描く）。

公式ポスターやジャケット画像は映画会社・写真家の著作物で、楽天アフィリエイトの
ガイドラインでも人物が写った画像の利用は禁止されている。そこで、作品ごとに
「象徴する物」を1つ選び（例：セッション→ドラム）、記号として描く。

モチーフの絵は Google の Noto Emoji（モノクロ版、SIL Open Font License 1.1）の
字形を使う。OFL は商用利用・動画への埋め込み・再配布を認めている
（assets/motif/NotoEmoji-OFL.txt）。
"""
from __future__ import annotations

import math
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from .backdrop import Palette
from .config import ROOT

FONT_PATH = ROOT / "assets" / "motif" / "NotoEmoji.ttf"
DEFAULT_MOTIF = "🎬"
INK = (18, 18, 22)


def clean(motif: str) -> str:
    """異体字セレクタ等を除いた1文字目。空なら既定のモチーフ。"""
    chars = [c for c in (motif or "") if not (0xFE00 <= ord(c) <= 0xFE0F or ord(c) == 0x200D)]
    return chars[0] if chars else DEFAULT_MOTIF


@lru_cache(maxsize=16)
def _font(size: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(FONT_PATH), size)
    try:
        font.set_variation_by_axes([600])  # 少し太めにして小さいタイルでも潰れないようにする
    except Exception:
        pass
    return font


def glyph_mask(motif: str, box: int) -> Image.Image:
    """モチーフを box×box に収まるよう中央に置いたマスク（L）。"""
    ch = clean(motif)
    font = _font(box)
    left, top, right, bottom = font.getbbox(ch)
    w, h = max(1, right - left), max(1, bottom - top)
    scale = box / max(w, h)
    if abs(scale - 1) > 0.02:
        font = _font(max(8, int(box * scale)))
        left, top, right, bottom = font.getbbox(ch)
        w, h = right - left, bottom - top
    mask = Image.new("L", (box, box), 0)
    ImageDraw.Draw(mask).text(((box - w) / 2 - left, (box - h) / 2 - top), ch, font=font, fill=255)
    return mask


def _mix(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def medallion(motif: str, diameter: int, pal: Palette) -> Image.Image:
    """アクセント色の円＋モチーフ。影の分だけ外側に余白を持った RGBA を返す。"""
    pad = int(diameter * 0.16)
    size = diameter + pad * 2
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))

    # 落ち影（下方向にずらしてぼかす）
    shadow = Image.new("L", (size, size), 0)
    ImageDraw.Draw(shadow).ellipse(
        (pad, pad + diameter * 0.035, pad + diameter, pad + diameter * 1.035), fill=150)
    shadow = shadow.filter(ImageFilter.GaussianBlur(diameter * 0.045))
    out.paste((0, 0, 0, 255), (0, 0), shadow)

    # 円（左上が明るい放射グラデーション）
    light = _mix(pal.accent, (255, 255, 255), 0.30)
    dark = _mix(pal.accent, (0, 0, 0), 0.12)
    disc = Image.new("RGB", (diameter, diameter), dark)
    grad = Image.radial_gradient("L").resize((diameter * 2, diameter * 2))
    grad = grad.crop((int(diameter * 0.62), int(diameter * 0.55),
                      int(diameter * 1.62), int(diameter * 1.55)))
    disc = Image.composite(Image.new("RGB", disc.size, dark), Image.new("RGB", disc.size, light),
                           grad)
    circle = Image.new("L", (diameter, diameter), 0)
    ImageDraw.Draw(circle).ellipse((0, 0, diameter - 1, diameter - 1), fill=255)

    # モチーフ（墨色）。うっすら明るい縁で円から浮かせる
    box = int(diameter * 0.56)
    gm = glyph_mask(motif, box)
    off = ((diameter - box) // 2, (diameter - box) // 2 + int(diameter * 0.01))
    full = Image.new("L", (diameter, diameter), 0)
    full.paste(gm, off)
    glow = full.filter(ImageFilter.GaussianBlur(diameter * 0.012))
    disc.paste(_mix(pal.accent, (255, 255, 255), 0.55), (0, 0), ImageChops.multiply(glow, Image.new("L", glow.size, 120)))
    disc.paste(INK, (0, 0), full)

    # 細い内側リング（印刷物っぽい仕上げ）
    ring = Image.new("L", (diameter, diameter), 0)
    inset = int(diameter * 0.045)
    ImageDraw.Draw(ring).ellipse((inset, inset, diameter - inset, diameter - inset),
                                 outline=255, width=max(2, diameter // 220))
    disc.paste(INK, (0, 0), ImageChops.multiply(ring, Image.new("L", ring.size, 90)))

    out.paste(disc, (pad, pad), circle)
    return out


def place_center(canvas: Image.Image, motif: str, diameter: int, pal: Palette, cy: int) -> int:
    """canvas の横中央・縦 cy にメダリオンを重ね、円の下端の y を返す。"""
    med = medallion(motif, diameter, pal)
    x = (canvas.width - med.width) // 2
    y = cy - med.height // 2
    canvas.alpha_composite(med, (x, y))
    return cy + diameter // 2


def orbit_ticks(draw: ImageDraw.ImageDraw, center: tuple[int, int], radius: int,
                pal: Palette, n: int = 60) -> None:
    """円の周りの目盛り（時計の文字盤のような装飾）。"""
    cx, cy = center
    for i in range(n):
        a = 2 * math.pi * i / n
        long = i % 5 == 0
        r1 = radius + (0 if long else 6)
        r2 = radius + (26 if long else 16)
        draw.line((cx + r1 * math.cos(a), cy + r1 * math.sin(a),
                   cx + r2 * math.cos(a), cy + r2 * math.sin(a)),
                  fill=(*pal.sub, 150 if long else 80), width=3 if long else 2)
