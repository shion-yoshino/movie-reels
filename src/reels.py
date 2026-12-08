"""リール本体の構成。タイポグラフィと手続き生成の背景だけで作る。

外部の画像素材（ポスター・スチル・予告編）は一切使わない。
"""
from __future__ import annotations

from PIL import Image, ImageDraw

from . import backdrop
from . import render as R
from .backdrop import Palette
from .config import resolve_fonts
from .movies import Movie
from .textutil import fit_font, load_font

MARGIN = 96          # 左右の余白
TOP_SAFE = 230       # Instagram の上部UIを避ける
BOTTOM_SAFE = 1560   # 下部UI（キャプション/ボタン）を避ける

WHITE = (255, 255, 255, 255)


class Design:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.size = (cfg["video"]["width"], cfg["video"]["height"])
        fonts = resolve_fonts(cfg)
        self.bold = fonts["bold"]
        self.regular = fonts["regular"]
        self.brand = cfg["brand"]
        self._cache: dict[tuple[str, int], object] = {}

    def font(self, weight: str, size: int):
        key = (weight, size)
        if key not in self._cache:
            self._cache[key] = load_font(self.bold if weight == "bold" else self.regular, size)
        return self._cache[key]

    @property
    def content_width(self) -> int:
        return self.size[0] - MARGIN * 2

    def layer(self) -> tuple[Image.Image, ImageDraw.ImageDraw]:
        img = Image.new("RGBA", self.size, (0, 0, 0, 0))
        return img, ImageDraw.Draw(img)


# --- 平日：1本紹介 --------------------------------------------------------

def build_single(movie: Movie, d: Design) -> list[R.Scene]:
    sec = d.cfg["weekday"]
    pal = backdrop.palette_for(movie.key)
    scenes: list[R.Scene] = []

    # 1) フック
    hook = movie.hook or movie.comment or "この1本、観たことある？"
    overlay, draw = d.layer()
    # 掴みの一言を画面中央に大きく。スマホで流し見しても一瞬で読める大きさにする
    font, lines = fit_font(hook, d.bold, d.content_width, 760, start_size=132,
                           min_size=64, line_gap=1.26, max_lines=5)
    block = len(lines) * int(font.size * 1.26)
    y = max(TOP_SAFE + 150, 860 - block // 2)
    R.draw_pill(draw, d.brand["series_label"], d.font("bold", 42), (MARGIN, y - 120),
                bg=(*pal.accent, 255), fg=(14, 14, 18, 255))
    y = R.draw_lines(draw, lines, font, (MARGIN, y), line_gap=1.26, shadow_offset=5)
    # 最初のコマから文字を出す。リールは冒頭1〜2秒で見続けるかが決まり、
    # フェードイン中の「背景だけ」のコマはスワイプされる原因になる
    scenes.append(_scene(movie.key + "#hook", sec["hook_sec"], overlay, d, pal,
                         zoom=(1.12, 1.0), in_dur=0.0))

    # 2) タイトルカード（この作品の「顔」。文字そのものを主役にする）
    deco, dd = d.layer()
    if movie.year:
        yf = d.font("bold", 460)
        yw = yf.getlength(movie.year)
        dd.text(((d.size[0] - yw) / 2, 560), movie.year, font=yf, fill=(*pal.accent, 34))

    overlay, draw = d.layer()
    tfont, tlines = fit_font(movie.title, d.bold, d.content_width, 620, start_size=132,
                             min_size=56, max_lines=4)
    block_h = len(tlines) * int(tfont.size * 1.22)
    y = 760 - block_h // 2
    _rule(draw, y - 56, d, pal, width=140)
    y = R.draw_lines(draw, tlines, tfont, (MARGIN, y), align="center",
                     box_width=d.content_width, line_gap=1.22)
    y += 34
    if movie.meta_line:
        y = R.draw_lines(draw, [movie.meta_line], d.font("regular", 40), (MARGIN, y),
                         align="center", box_width=d.content_width, fill=(*pal.sub, 235))
    _rule(draw, y + 46, d, pal, width=140)
    scenes.append(_scene(movie.key + "#title", sec["title_sec"], overlay, d, pal,
                         zoom=(1.0, 1.09), deco=deco))

    # 3) ひとこと
    if movie.comment:
        overlay, draw = d.layer()
        y = 640
        R.draw_pill(draw, "ここが好き", d.font("bold", 44), (MARGIN, y),
                    bg=(*pal.accent, 255), fg=(14, 14, 18, 255))
        y += 148
        cfont, clines = fit_font(movie.comment, d.bold, d.content_width, BOTTOM_SAFE - y,
                                 start_size=76, min_size=42, max_lines=6)
        R.draw_lines(draw, clines, cfont, (MARGIN, y), line_gap=1.36)
        scenes.append(_scene(movie.key + "#comment", sec["comment_sec"], overlay, d, pal,
                             zoom=(1.10, 1.0)))

    # 4) もう一言（任意）
    if movie.extra:
        overlay, draw = d.layer()
        y = 660
        R.draw_pill(draw, "こんな人に", d.font("bold", 44), (MARGIN, y),
                    bg=(255, 255, 255, 235), fg=(16, 16, 20, 255))
        y += 148
        efont, elines = fit_font(movie.extra, d.regular, d.content_width, BOTTOM_SAFE - y,
                                 start_size=58, min_size=36, max_lines=6)
        R.draw_lines(draw, elines, efont, (MARGIN, y), line_gap=1.44)
        scenes.append(_scene(movie.key + "#extra", sec["extra_sec"], overlay, d, pal,
                             zoom=(1.0, 1.10)))

    scenes.append(_outro(d, sec["outro_sec"], pal, movie.key + "#outro"))
    return scenes


# --- 土曜：5選 ------------------------------------------------------------

def build_top5(theme: str, items: list[Movie], d: Design) -> list[R.Scene]:
    sec = d.cfg["saturday"]
    pal = backdrop.palette_for(theme)
    scenes: list[R.Scene] = []

    # イントロ
    overlay, draw = d.layer()
    y = TOP_SAFE + 150
    R.draw_pill(draw, d.brand["series_label_sat"], d.font("bold", 42), (MARGIN, y),
                bg=(*pal.accent, 255), fg=(14, 14, 18, 255))
    y += 165
    tfont, tlines = fit_font(theme, d.bold, d.content_width, 560, start_size=116,
                             min_size=60, max_lines=4)
    y = R.draw_lines(draw, tlines, tfont, (MARGIN, y), line_gap=1.26)
    y += 44
    R.draw_lines(draw, [f"{len(items)}選　最後まで観てね →"], d.font("regular", 44),
                 (MARGIN, y), fill=(*pal.accent, 255))
    scenes.append(_scene(theme + "#intro", sec["intro_sec"], overlay, d, pal, zoom=(1.14, 1.0),
                         in_dur=0.0))

    # 各作品（順位を巨大な数字で見せる）
    for i, movie in enumerate(items, start=1):
        item_pal = backdrop.palette_for(movie.key)

        deco, dd = d.layer()
        nf = d.font("bold", 620)
        nw = nf.getlength(str(i))
        dd.text(((d.size[0] - nw) / 2, 430), str(i), font=nf, fill=(*item_pal.accent, 40))

        overlay, draw = d.layer()
        y = TOP_SAFE + 70
        R.draw_pill(draw, f"第{i}位", d.font("bold", 46), (MARGIN, y),
                    bg=(*item_pal.accent, 255), fg=(14, 14, 18, 255))

        tfont, tlines = fit_font(movie.title, d.bold, d.content_width, 470, start_size=112,
                                 min_size=52, max_lines=4)
        block_h = len(tlines) * int(tfont.size * 1.22)
        y = 830 - block_h // 2
        y = R.draw_lines(draw, tlines, tfont, (MARGIN, y), align="center",
                         box_width=d.content_width, line_gap=1.22)
        y += 26
        if movie.meta_line:
            y = R.draw_lines(draw, [movie.meta_line], d.font("regular", 38), (MARGIN, y),
                             align="center", box_width=d.content_width, fill=(*item_pal.sub, 230))
        y += 40
        if movie.comment:
            _rule(draw, y, d, item_pal, width=110)
            y += 54
            nfont, nlines = fit_font(movie.comment, d.regular, d.content_width - 40,
                                     BOTTOM_SAFE - y, start_size=52, min_size=34, max_lines=4)
            R.draw_lines(draw, nlines, nfont, (MARGIN + 20, y), align="center",
                         box_width=d.content_width - 40, line_gap=1.38)

        scenes.append(_scene(movie.key + f"#rank{i}", sec["item_sec"], overlay, d, item_pal,
                             zoom=(1.0, 1.10), deco=deco))

    scenes.append(_outro(d, sec["outro_sec"], pal, theme + "#outro"))
    return scenes


# --- 共通パーツ -----------------------------------------------------------

def _rule(draw: ImageDraw.ImageDraw, y: int, d: Design, pal: Palette, width: int = 130) -> None:
    """中央寄せの短い区切り線。"""
    cx = d.size[0] / 2
    draw.rounded_rectangle((cx - width / 2, y, cx + width / 2, y + 6), radius=3,
                           fill=(*pal.accent, 220))


def _outro(d: Design, duration: float, pal: Palette, key: str) -> R.Scene:
    W = d.size[0]
    overlay, draw = d.layer()
    y = 700
    font, lines = fit_font(d.brand["outro_title"], d.bold, d.content_width, 480,
                           start_size=116, min_size=60, max_lines=3)
    y = R.draw_lines(draw, lines, font, (MARGIN, y), align="center",
                     box_width=d.content_width, line_gap=1.26)
    y += 40
    y = R.draw_lines(draw, d.brand["outro_sub"].split("\n"), d.font("regular", 42),
                     (MARGIN, y), align="center", box_width=d.content_width,
                     fill=(*pal.accent, 255), line_gap=1.40)
    y += 46
    handle = d.brand.get("handle", "")
    if handle:
        hf = d.font("bold", 46)
        hw = hf.getlength(handle) + 56
        R.draw_pill(draw, handle, hf, ((W - hw) / 2, y), bg=(255, 255, 255, 240),
                    fg=(16, 16, 20, 255))
    return _scene(key, duration, overlay, d, pal, zoom=(1.10, 1.0))


def _scene(key: str, duration: float, overlay: Image.Image, d: Design, pal: Palette,
           zoom=(1.0, 1.10), deco: Image.Image | None = None,
           in_dur: float = 0.45) -> R.Scene:
    """背景生成 → ビネット → 装飾 → グレイン → テキストの順に重ねる。"""
    W, H = d.size
    base, _ = backdrop.build((W, H), key, palette=pal)
    kb = R.ken_burns(base, (W, H), zoom, (0.5, 0.5), (0.5, 0.5), duration)
    vig = backdrop.vignette((W, H))
    grains = backdrop.grain_layers((W, H))

    def frame(t: float) -> Image.Image:
        img = kb(t)
        img.paste(vig, (0, 0), vig)
        if deco is not None:
            img.paste(deco, (0, 0), deco)
        g = grains[int(t * 12) % len(grains)]
        img.paste(g, (0, 0), g)
        return R.apply_overlay(img, overlay, t, in_dur=in_dur)

    return R.Scene(duration, frame)
