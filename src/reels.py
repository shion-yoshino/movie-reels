"""リール本体の構成。タイポグラフィ・手続き生成の背景・オリジナルのモチーフ（poster.py）で作る。

外部の画像素材（公式ポスター・ジャケット・スチル・予告編）は一切使わない。
"""
from __future__ import annotations

from PIL import Image, ImageDraw

from . import backdrop, poster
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
    # 最初のコマに「モチーフ・作品名・掴みの一言」をまとめて出す。冒頭2〜3秒で離脱されていて
    # （平均視聴2.9秒）、何の映画か分からないうちにスワイプされていたため、作品名を先に見せる
    hook = movie.hook or movie.comment or "この1本、観たことある？"
    overlay, draw = d.layer()
    y = poster.place_center(overlay, movie.motif, 230, pal, TOP_SAFE + 210) + 60
    draw = ImageDraw.Draw(overlay)
    # 作品名はなるべく1行（無理なら2行）で大きく
    for max_lines, min_size in ((1, 84), (2, 64), (3, 56)):
        tfont, tlines = fit_font(movie.title, d.bold, d.content_width, 330, start_size=120,
                                 min_size=min_size, line_gap=1.14, max_lines=max_lines)
        if R.sanitize(movie.title).replace(" ", "") == "".join(tlines).replace(" ", ""):
            break
    y = R.draw_lines(draw, tlines, tfont, (MARGIN, y), align="center", box_width=d.content_width,
                     line_gap=1.14, fill=(*pal.accent, 255), shadow_offset=5)
    if movie.year:
        y = R.draw_lines(draw, [movie.year], d.font("regular", 40), (MARGIN, y + 6), align="center",
                         box_width=d.content_width, fill=(*pal.sub, 230))
    y += 70
    font, lines = fit_font(hook, d.bold, d.content_width, BOTTOM_SAFE - y, start_size=96,
                           min_size=56, line_gap=1.26, max_lines=4)
    R.draw_lines(draw, lines, font, (MARGIN, y), align="center", box_width=d.content_width,
                 line_gap=1.26, shadow_offset=5)
    scenes.append(_scene(movie.key + "#hook", sec["hook_sec"], overlay, d, pal,
                         zoom=(1.12, 1.0), in_dur=0.0))

    # 2) タイトルカード（この作品の「顔」。表紙と同じミニマルポスター）
    from .cover import poster_layer  # cover は reels を import しているので遅延 import
    overlay = poster_layer(movie, d, pal, label=None, with_hook=False)
    scenes.append(_scene(movie.key + "#title", sec["title_sec"], overlay, d, pal,
                         zoom=(1.0, 1.09)))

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

    # 4) もう一言（任意。尺を短くするため既定ではキャプションだけに載せる）
    if movie.extra and sec.get("include_extra", False):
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

def build_top5(theme: str, items: list[Movie], d: Design, label: str | None = None) -> list[R.Scene]:
    sec = d.cfg["saturday"]
    pal = backdrop.palette_for(theme)
    scenes: list[R.Scene] = []

    # イントロ
    overlay, draw = d.layer()
    y = TOP_SAFE + 150
    R.draw_pill(draw, label or d.brand["series_label_sat"], d.font("bold", 42), (MARGIN, y),
                bg=(*pal.accent, 255), fg=(14, 14, 18, 255))
    y += 165
    tfont, tlines = fit_font(theme, d.bold, d.content_width, 560, start_size=116,
                             min_size=60, max_lines=4)
    y = R.draw_lines(draw, tlines, tfont, (MARGIN, y), line_gap=1.26)
    y += 44
    y = R.draw_lines(draw, [f"{len(items)}選　最後まで観てね →"], d.font("regular", 44),
                     (MARGIN, y), fill=(*pal.accent, 255))
    # 最初のコマから絵があるように、紹介する作品のモチーフを並べる
    n = max(1, len(items))
    dia = min(170, (d.content_width - 24 * (n - 1)) // n)
    row_w = n * dia + 24 * (n - 1)
    cy = y + 90 + dia // 2
    for i, movie in enumerate(items):
        med = poster.medallion(movie.motif, dia, backdrop.palette_for(movie.key))
        cx = MARGIN + (d.content_width - row_w) // 2 + i * (dia + 24) + dia // 2
        overlay.alpha_composite(med, (cx - med.width // 2, cy - med.height // 2))
    draw = ImageDraw.Draw(overlay)
    scenes.append(_scene(theme + "#intro", sec["intro_sec"], overlay, d, pal, zoom=(1.14, 1.0),
                         in_dur=0.0))

    # 各作品（順位を巨大な数字で見せる）
    for i, movie in enumerate(items, start=1):
        item_pal = backdrop.palette_for(movie.key)

        overlay, draw = d.layer()
        y = TOP_SAFE + 70
        R.draw_pill(draw, f"第{i}位", d.font("bold", 46), (MARGIN, y),
                    bg=(*item_pal.accent, 255), fg=(14, 14, 18, 255))

        # 作品のモチーフ（ミニマルポスターの円）
        y = poster.place_center(overlay, movie.motif, 400, item_pal, 640) + 70
        draw = ImageDraw.Draw(overlay)

        tfont, tlines = fit_font(movie.title, d.bold, d.content_width, 300, start_size=104,
                                 min_size=52, max_lines=3)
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
                             zoom=(1.0, 1.10)))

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
