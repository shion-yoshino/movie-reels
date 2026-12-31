"""リールのカバー画像（サムネイル）を作る。

Instagram のプロフィール一覧では、9:16 のカバーの中央 3:4（y=240〜1680）だけが
切り取られて表示される。作品名など見せたい情報はすべてその範囲に収める。
カバーを指定しないと、動画の最初のコマ（文字のフェードイン前の背景だけ）が
サムネイルになってしまい、何の投稿か分からなくなる。
"""
from __future__ import annotations

from PIL import Image, ImageDraw

from . import backdrop, poster
from . import render as R
from .movies import Movie
from .reels import MARGIN, Design
from .textutil import fit_font

GRID_TOP = 300      # 一覧で見える範囲（3:4）の上端 + 余白
GRID_BOTTOM = 1620  # 同 下端 - 余白


def _base(d: Design, key: str, pal: backdrop.Palette) -> Image.Image:
    W, H = d.size
    img = backdrop.mesh_gradient((W, H), pal, key)
    vig = backdrop.vignette((W, H))
    img.paste(vig, (0, 0), vig)
    return img


def _center_pill(draw: ImageDraw.ImageDraw, d: Design, text: str, y: int,
                 pal: backdrop.Palette, size: int = 48) -> int:
    font = d.font("bold", size)
    w = font.getlength(R.sanitize(text)) + 60
    _, bottom = R.draw_pill(draw, text, font, ((d.size[0] - w) / 2, y),
                            bg=(*pal.accent, 255), fg=(14, 14, 18, 255), pad_x=30, pad_y=14)
    return bottom


def _rule(draw: ImageDraw.ImageDraw, d: Design, y: int, pal: backdrop.Palette, width: int = 150):
    cx = d.size[0] / 2
    draw.rounded_rectangle((cx - width / 2, y, cx + width / 2, y + 7), radius=3,
                           fill=(*pal.accent, 230))


def poster_layer(movie: Movie, d: Design, pal: backdrop.Palette, label: str | None,
                 with_hook: bool = True) -> Image.Image:
    """ミニマルポスター（モチーフの円＋作品名）の前景。表紙と動画のタイトル画面で共用する。"""
    layer, draw = d.layer()
    if label:
        _center_pill(draw, d, label, GRID_TOP + 20, pal, size=44)

    # モチーフの円。周りに時計の文字盤のような目盛りを付けてポスターらしくする
    cy, dia = 770, 540
    poster.orbit_ticks(draw, (d.size[0] // 2, cy), dia // 2 + 22, pal)
    poster.place_center(layer, movie.motif, dia, pal, cy)
    draw = ImageDraw.Draw(layer)

    # 作品名を大きく。一覧の小さいタイルでも読めることを最優先にする
    # 行末の「・」「、」は禁則でぶら下がるので、その分だけ幅に余裕を残す
    y = cy + dia // 2 + 92
    tfont, tlines = fit_font(movie.title, d.bold, d.content_width - 90, 300, start_size=132,
                             min_size=64, line_gap=1.16, max_lines=3)
    y = R.draw_lines(draw, tlines, tfont, (MARGIN, y), align="center",
                     box_width=d.content_width, line_gap=1.16, shadow_offset=5)
    y += 18
    if movie.meta_line:
        y = R.draw_lines(draw, [movie.meta_line], d.font("regular", 42), (MARGIN, y),
                         align="center", box_width=d.content_width, fill=(*pal.sub, 235))

    # 掴みの一言（一覧の範囲内に収まる場合だけ）
    if with_hook and movie.hook and GRID_BOTTOM - (y + 50) >= 46:
        _rule(draw, d, y + 26, pal, width=110)
        hfont, hlines = fit_font(movie.hook, d.bold, d.content_width - 40,
                                 GRID_BOTTOM - (y + 60), start_size=46, min_size=34,
                                 line_gap=1.30, max_lines=2)
        R.draw_lines(draw, hlines, hfont, (MARGIN + 20, y + 60), align="center",
                     box_width=d.content_width - 40, line_gap=1.30, fill=(*pal.accent, 255))
    return layer


def single(movie: Movie, d: Design) -> Image.Image:
    pal = backdrop.palette_for(movie.key)
    img = _base(d, movie.key + "#cover", pal).convert("RGBA")
    img.alpha_composite(poster_layer(movie, d, pal, d.brand["series_label"]))
    return img.convert("RGB")


def top5(theme: str, items: list[Movie], d: Design, label: str | None = None) -> Image.Image:
    W, H = d.size
    pal = backdrop.palette_for(theme)
    img = _base(d, theme + "#cover", pal).convert("RGBA")

    layer, draw = d.layer()
    y = _center_pill(draw, d, label or d.brand["series_label_sat"], GRID_TOP + 30, pal)

    tfont, tlines = fit_font(theme, d.bold, d.content_width, 380, start_size=128,
                             min_size=64, line_gap=1.20, max_lines=3)
    y = R.draw_lines(draw, tlines, tfont, (MARGIN, y + 50), align="center",
                     box_width=d.content_width, line_gap=1.20, shadow_offset=5)
    _rule(draw, d, y + 30, pal)
    y += 90

    # 5作品を順位つきで並べる
    n = max(1, len(items))
    row = min(150, (GRID_BOTTOM - y) // n)
    num_font = d.font("bold", int(row * 0.62))
    dia = int(row * 0.74)
    name_x = MARGIN + 70 + dia + 28
    name_w = d.size[0] - MARGIN - name_x
    for i, movie in enumerate(items, start=1):
        draw.text((MARGIN, y + (row - num_font.size) / 2 - 6), str(i), font=num_font,
                  fill=(*pal.accent, 255))
        med = poster.medallion(movie.motif, dia, backdrop.palette_for(movie.key))
        layer.alpha_composite(med, (MARGIN + 70 - (med.width - dia) // 2,
                                    int(y + row / 2 - med.height / 2)))
        draw = ImageDraw.Draw(layer)
        # まず1行に収まる大きさを探し、どうしても無理な長い題名だけ2行にする
        nfont, nlines = fit_font(movie.title, d.bold, name_w, row - 10,
                                 start_size=int(row * 0.46), min_size=30, line_gap=1.15,
                                 max_lines=1)
        if nfont.getlength(R.sanitize(movie.title)) > name_w:
            nfont, nlines = fit_font(movie.title, d.bold, name_w, row - 10,
                                     start_size=int(row * 0.40), min_size=26, line_gap=1.15,
                                     max_lines=2)
        block = len(nlines) * int(nfont.size * 1.15)
        R.draw_lines(draw, nlines, nfont, (name_x, y + (row - block) / 2), line_gap=1.15)
        y += row

    img.alpha_composite(layer)
    return img.convert("RGB")
