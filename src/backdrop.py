"""背景をその場で合成する。外部の画像素材を一切使わないので権利がクリーン。

メッシュグラデーション + フィルムグレイン + ビネットの3層構成。
作品タイトルからパレットを決定論的に選ぶので、同じ作品なら毎回同じ色になり、
違う作品なら違う色になる。
"""
from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass, field

from PIL import Image, ImageDraw, ImageFilter


@dataclass(frozen=True)
class Palette:
    name: str
    bg: tuple[int, int, int]
    blobs: tuple[tuple[int, int, int], ...]
    accent: tuple[int, int, int]
    sub: tuple[int, int, int] = field(default=(235, 235, 240))


PALETTES: tuple[Palette, ...] = (
    Palette("indigo-magenta", (12, 10, 28),
            ((58, 32, 96), (120, 34, 96), (28, 24, 72), (92, 40, 130)), (255, 138, 200)),
    Palette("charcoal-amber", (18, 15, 12),
            ((72, 48, 18), (128, 82, 20), (40, 30, 16), (96, 62, 24)), (255, 190, 92)),
    Palette("midnight-teal", (8, 18, 26),
            ((16, 58, 74), (20, 92, 96), (12, 38, 56), (24, 74, 88)), (94, 232, 216)),
    Palette("wine-orange", (24, 10, 14),
            ((84, 22, 34), (128, 44, 30), (52, 16, 24), (110, 34, 28)), (255, 146, 92)),
    Palette("forest-lime", (10, 20, 14),
            ((22, 62, 38), (34, 88, 44), (14, 42, 28), (28, 76, 40)), (166, 232, 118)),
    Palette("slate-rose", (16, 16, 22),
            ((52, 48, 68), (96, 56, 78), (34, 32, 48), (78, 52, 74)), (255, 154, 168)),
    Palette("noir-gold", (10, 10, 10),
            ((44, 40, 30), (86, 72, 34), (26, 24, 20), (66, 56, 30)), (240, 200, 110)),
    Palette("navy-cyan", (8, 14, 32),
            ((20, 40, 90), (26, 70, 128), (14, 28, 66), (24, 56, 112)), (110, 200, 255)),
)


def palette_for(key: str) -> Palette:
    """タイトルなどの文字列から決定論的にパレットを選ぶ。"""
    digest = hashlib.md5(key.encode("utf-8")).digest()
    return PALETTES[digest[0] % len(PALETTES)]


def _seed(key: str) -> int:
    return int.from_bytes(hashlib.md5(key.encode("utf-8")).digest()[:4], "big")


def mesh_gradient(size: tuple[int, int], palette: Palette, key: str,
                  blobs: int = 6) -> Image.Image:
    """小さいキャンバスに色の塊を描いてぼかし、拡大してメッシュグラデーションにする。"""
    w, h = size
    sw, sh = 44, max(1, round(44 * h / w))
    small = Image.new("RGB", (sw, sh), palette.bg)
    draw = ImageDraw.Draw(small)
    rng = random.Random(_seed(key))

    # アクセント色をわずかに混ぜた「光溜まり」を1つ入れると、
    # 一色に沈まず奥行きが出る
    glow = tuple(int(palette.bg[i] + (palette.accent[i] - palette.bg[i]) * 0.32)
                 for i in range(3))
    pool = list(palette.blobs) + [glow]

    for i in range(blobs):
        cx = rng.uniform(-0.20, 1.20) * sw
        cy = (i + rng.uniform(0.05, 0.95)) / blobs * sh
        r = rng.uniform(0.26, 0.78) * sw
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=pool[i % len(pool)])
    # 光溜まりは最後に一度だけ、画面の上寄りに置く
    gx, gy = rng.uniform(0.15, 0.85) * sw, rng.uniform(0.10, 0.40) * sh
    gr = rng.uniform(0.30, 0.46) * sw
    draw.ellipse((gx - gr, gy - gr, gx + gr, gy + gr), fill=glow)

    small = small.filter(ImageFilter.GaussianBlur(sw * 0.24))
    return small.resize((w, h), Image.BICUBIC)


_grain_cache: dict[tuple, list[Image.Image]] = {}


def grain_layers(size: tuple[int, int], count: int = 6, sigma: float = 26.0,
                 alpha: int = 15) -> list[Image.Image]:
    """フィルムグレインのレイヤーを数枚作って使い回す（毎フレーム生成すると重い）。"""
    key = (size, count, sigma, alpha)
    if key in _grain_cache:
        return _grain_cache[key]
    w, h = size
    layers = []
    for _ in range(count):
        noise = Image.effect_noise((w // 2, h // 2), sigma).resize((w, h), Image.NEAREST)
        layer = noise.convert("RGB").convert("RGBA")
        layer.putalpha(alpha)
        layers.append(layer)
    _grain_cache[key] = layers
    return layers


_vignette_cache: dict[tuple, Image.Image] = {}


def vignette(size: tuple[int, int], strength: int = 150) -> Image.Image:
    """四隅を落とす円形ビネット（RGBA）。"""
    key = (size, strength)
    if key in _vignette_cache:
        return _vignette_cache[key]
    w, h = size
    # 小さいキャンバスで中心からの距離を計算し、拡大して滑らかにする
    sw, sh = 128, round(128 * h / w)
    mask = Image.new("L", (sw, sh), 0)
    px = mask.load()
    cx, cy = sw / 2, sh / 2
    far = math.hypot(cx, cy)
    for y in range(sh):
        for x in range(sw):
            d = math.hypot(x - cx, y - cy) / far
            p = max(0.0, (d - 0.45) / 0.55)
            px[x, y] = int(strength * (p ** 1.6))
    mask = mask.resize((w, h), Image.BICUBIC)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    layer.putalpha(mask)
    _vignette_cache[key] = layer
    return layer


def build(size: tuple[int, int], key: str, palette: Palette | None = None,
          zoom_margin: float = 1.18) -> tuple[Image.Image, Palette]:
    """カメラワーク用に一回り大きい背景板を返す。"""
    pal = palette or palette_for(key)
    w, h = size
    big = (round(w * zoom_margin), round(h * zoom_margin))
    return mesh_gradient(big, pal, key), pal
