"""リール本体の構成（平日の1本紹介 / 土曜の5選）。"""
from __future__ import annotations

from PIL import Image, ImageDraw

from . import render as R
from .config import resolve_fonts
from .textutil import fit_font, load_font
from .tmdb import Movie, download

MARGIN = 92          # 左右の余白
TOP_SAFE = 210       # Instagram の上部UIを避ける
BOTTOM_SAFE = 1590   # 下部UI（キャプション/ボタン）を避ける


class Design:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.size = (cfg["video"]["width"], cfg["video"]["height"])
        fonts = resolve_fonts(cfg)
        self.bold = fonts["bold"]
        self.regular = fonts["regular"]
        brand = cfg["brand"]
        self.accent = R.hex_rgb(brand["accent"])
        self.sub_accent = R.hex_rgb(brand["sub_accent"])
        self.brand = brand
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


def _image_for(movie: Movie, prefer: str) -> Image.Image:
    """backdrop / poster を取得。無い方は代替で埋める。"""
    url = movie.backdrop_url if prefer == "backdrop" else movie.poster_url
    url = url or movie.poster_url or movie.backdrop_url
    if not url:
        raise SystemExit(f"「{movie.title}」の画像が TMDB に見つかりません。")
    return R.load_rgb(download(url))


def _meta_line(movie: Movie) -> str:
    parts = [movie.year, movie.runtime_text, " / ".join(movie.genres)]
    return "　".join(p for p in parts if p)


# --- 平日：1本紹介 --------------------------------------------------------

def build_single(movie: Movie, comment: str, d: Design) -> list[R.Scene]:
    cfg = d.cfg
    W, H = d.size
    sec = cfg["weekday"]
    scenes: list[R.Scene] = []

    # 1) フック（キャッチコピーがあればそれ、無ければ ひとこと を流用）
    comment = comment.strip()
    if movie.tagline:
        hook_text, comment_used = movie.tagline, False
    elif comment:
        hook_text, comment_used = comment, True
    else:
        hook_text, comment_used = f"{movie.year}年、これは観ておきたい。", False

    overlay, draw = d.layer()
    y = TOP_SAFE + 120
    pill_font = d.font("bold", 38)
    R.draw_pill(draw, cfg["brand"]["series_label"], pill_font, (MARGIN, y),
                bg=(*d.accent, 255))
    y += 130
    font, lines = fit_font(hook_text, d.bold, d.content_width, 720, start_size=96,
                           min_size=52, max_lines=5)
    y = R.draw_lines(draw, lines, font, (MARGIN, y), line_gap=1.30)
    y += 34
    sub = d.font("regular", 40)
    R.draw_lines(draw, [f"『{movie.title}』"], sub, (MARGIN, y), fill=(*d.accent, 255))
    scenes.append(_photo_scene(_image_for(movie, "backdrop"), sec["hook_sec"], overlay, d,
                               zoom=(1.10, 1.0), darken=0.62, in_dur=0.5))

    # 2) ポスター＋基本情報
    poster = _image_for(movie, "poster")
    card_w = 620
    card_h = round(card_w * poster.height / poster.width)
    card = poster.resize((card_w, card_h), Image.LANCZOS)
    card_xy = ((W - card_w) // 2, TOP_SAFE + 40)

    card_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    R.paste_card(card_layer, card, card_xy, radius=26, shadow=54)

    overlay, draw = d.layer()
    y = card_xy[1] + card_h + 56
    tfont, tlines = fit_font(movie.title, d.bold, d.content_width, 230, start_size=76,
                             min_size=42, max_lines=2)
    y = R.draw_lines(draw, tlines, tfont, (MARGIN, y), align="center",
                     box_width=d.content_width, line_gap=1.24)
    y += 18
    mfont = d.font("regular", 36)
    meta = _meta_line(movie)
    if meta:
        y = R.draw_lines(draw, [meta], mfont, (MARGIN, y), align="center",
                         box_width=d.content_width, fill=(225, 225, 230, 255))
    y += 30
    star = d.font("bold", 44)
    rating = f"★ {movie.rating_text}"
    rw = star.getlength(rating) + 52
    R.draw_pill(draw, rating, star, ((W - rw) / 2, y), bg=(*d.accent, 255))

    bg = R.blurred_backdrop(poster, W, H, blur=54, darken=0.58)
    scenes.append(_composited_scene(bg, card_layer, overlay, sec["poster_sec"], d,
                                    zoom=(1.0, 1.08)))

    # 3) あらすじ
    overlay, draw = d.layer()
    y = 700
    head = d.font("bold", 46)
    R.draw_pill(draw, "あらすじ", head, (MARGIN, y), bg=(*d.sub_accent, 255),
                fg=(255, 255, 255, 255))
    y += 132
    body_font, body_lines = fit_font(movie.overview or "（あらすじ情報なし）", d.regular,
                                     d.content_width, BOTTOM_SAFE - y, start_size=46,
                                     min_size=32, max_lines=8)
    R.draw_lines(draw, body_lines, body_font, (MARGIN, y), line_gap=1.44)
    scenes.append(_photo_scene(_image_for(movie, "backdrop"), sec["synopsis_sec"], overlay, d,
                               zoom=(1.0, 1.12), focus_to=(0.5, 0.42), darken=0.70))

    # 4) ひとこと（フックで使い切っていない場合のみ）
    if comment and not comment_used:
        overlay, draw = d.layer()
        y = 700
        R.draw_pill(draw, "ここが好き", d.font("bold", 46), (MARGIN, y), bg=(*d.accent, 255))
        y += 140
        cfont, clines = fit_font(comment, d.bold, d.content_width, BOTTOM_SAFE - y,
                                 start_size=68, min_size=40, max_lines=6)
        R.draw_lines(draw, clines, cfont, (MARGIN, y), line_gap=1.38)
        scenes.append(_photo_scene(poster, sec["comment_sec"], overlay, d,
                                   zoom=(1.12, 1.02), darken=0.72))

    scenes.append(_outro(d, sec["outro_sec"], poster))
    return scenes


# --- 土曜：5選 ------------------------------------------------------------

def build_top5(theme: str, items: list[tuple[Movie, str]], d: Design) -> list[R.Scene]:
    cfg = d.cfg
    W, H = d.size
    sec = cfg["saturday"]
    scenes: list[R.Scene] = []

    # イントロ
    overlay, draw = d.layer()
    y = TOP_SAFE + 180
    R.draw_pill(draw, cfg["brand"]["series_label_sat"], d.font("bold", 40), (MARGIN, y),
                bg=(*d.accent, 255))
    y += 150
    tfont, tlines = fit_font(theme, d.bold, d.content_width, 560, start_size=104,
                             min_size=56, max_lines=4)
    y = R.draw_lines(draw, tlines, tfont, (MARGIN, y), line_gap=1.28)
    y += 40
    R.draw_lines(draw, [f"{len(items)}選　最後まで観てね →"], d.font("regular", 42), (MARGIN, y),
                 fill=(*d.accent, 255), line_gap=1.35)
    intro_img = _image_for(items[0][0], "backdrop")
    scenes.append(_photo_scene(intro_img, sec["intro_sec"], overlay, d,
                               zoom=(1.14, 1.0), darken=0.68))

    # 各作品
    for i, (movie, note) in enumerate(items, start=1):
        poster = _image_for(movie, "poster")
        card_w = 500
        card_h = round(card_w * poster.height / poster.width)
        card = poster.resize((card_w, card_h), Image.LANCZOS)
        card_xy = ((W - card_w) // 2, TOP_SAFE + 130)

        card_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        R.paste_card(card_layer, card, card_xy, radius=22, shadow=48)

        overlay, draw = d.layer()
        rank_font = d.font("bold", 150)
        draw.text((MARGIN - 6, TOP_SAFE - 60), f"{i}", font=rank_font,
                  fill=(*d.accent, 255), stroke_width=0)
        draw.text((MARGIN + rank_font.getlength(str(i)) + 6, TOP_SAFE + 42),
                  "位", font=d.font("bold", 52), fill=(*d.accent, 255))

        y = card_xy[1] + card_h + 46
        tfont, tlines = fit_font(movie.title, d.bold, d.content_width, 200, start_size=66,
                                 min_size=38, max_lines=2)
        y = R.draw_lines(draw, tlines, tfont, (MARGIN, y), align="center",
                         box_width=d.content_width, line_gap=1.22)
        y += 12
        meta = f"{movie.year}　★{movie.rating_text}"
        y = R.draw_lines(draw, [meta], d.font("regular", 34), (MARGIN, y), align="center",
                         box_width=d.content_width, fill=(225, 225, 230, 255))
        y += 34
        if note.strip():
            nfont, nlines = fit_font(note.strip(), d.regular, d.content_width - 40,
                                     BOTTOM_SAFE - y, start_size=44, min_size=30, max_lines=3)
            R.draw_lines(draw, nlines, nfont, (MARGIN + 20, y), align="center",
                         box_width=d.content_width - 40, line_gap=1.36)

        bg = R.blurred_backdrop(poster, W, H, blur=56, darken=0.60)
        scenes.append(_composited_scene(bg, card_layer, overlay, sec["item_sec"], d,
                                        zoom=(1.0, 1.09)))

    scenes.append(_outro(d, sec["outro_sec"], _image_for(items[-1][0], "poster")))
    return scenes


# --- 共通パーツ -----------------------------------------------------------

def _outro(d: Design, duration: float, image: Image.Image) -> R.Scene:
    W, H = d.size
    overlay, draw = d.layer()
    y = 700
    font, lines = fit_font(d.brand["outro_title"], d.bold, d.content_width, 480,
                           start_size=110, min_size=60, max_lines=3)
    y = R.draw_lines(draw, lines, font, (MARGIN, y), align="center",
                     box_width=d.content_width, line_gap=1.26)
    y += 44
    y = R.draw_lines(draw, d.brand["outro_sub"].split("\n"), d.font("regular", 42),
                     (MARGIN, y), align="center", box_width=d.content_width,
                     fill=(*d.accent, 255), line_gap=1.40)
    y += 40
    handle = d.brand.get("handle", "")
    if handle:
        hf = d.font("bold", 44)
        hw = hf.getlength(handle) + 52
        R.draw_pill(draw, handle, hf, ((W - hw) / 2, y), bg=(255, 255, 255, 240),
                    fg=(18, 18, 20, 255))
    return _photo_scene(image, duration, overlay, d, zoom=(1.10, 1.0), darken=0.78)


def _photo_scene(image: Image.Image, duration: float, overlay: Image.Image, d: Design,
                 zoom=(1.0, 1.10), focus_from=(0.5, 0.5), focus_to=(0.5, 0.5),
                 darken: float = 0.55, in_dur: float = 0.45) -> R.Scene:
    W, H = d.size
    if darken > 0:
        shade = Image.new("RGB", image.size, (8, 8, 12))
        image = Image.blend(image, shade, darken)
    kb = R.ken_burns(image, (W, H), zoom, focus_from, focus_to, duration)
    veil = R.scrim((W, H), top_alpha=90, bottom_alpha=170, start=0.0)

    def frame(t: float) -> Image.Image:
        base = kb(t)
        base.paste(veil, (0, 0), veil)
        return R.apply_overlay(base, overlay, t, in_dur=in_dur)

    return R.Scene(duration, frame)


def _composited_scene(bg: Image.Image, card_layer: Image.Image, overlay: Image.Image,
                      duration: float, d: Design, zoom=(1.0, 1.08)) -> R.Scene:
    W, H = d.size
    kb = R.ken_burns(bg, (W, H), zoom, (0.5, 0.5), (0.5, 0.5), duration)

    def frame(t: float) -> Image.Image:
        base = kb(t)
        base.paste(card_layer, (0, 0), card_layer)
        return R.apply_overlay(base, overlay, t, in_dur=0.45)

    return R.Scene(duration, frame)
