"""動画レンダリングの基盤。PIL でフレームを作り、ffmpeg に生データを流し込む。"""
from __future__ import annotations

import math
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Sequence

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .textutil import sanitize


# --- ffmpeg --------------------------------------------------------------

_WIN_GUESSES = [
    r"C:\ffmpeg\bin\ffmpeg.exe",
    r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
]


def ffmpeg_path() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for guess in _WIN_GUESSES:
        if Path(guess).exists():
            return guess
    raise SystemExit(
        "ffmpeg が見つかりません。\n"
        "  Windows: winget install --id Gyan.FFmpeg -e\n"
        "  （インストール後、新しいターミナルを開き直してください）"
    )


# --- 画像ユーティリティ ---------------------------------------------------

def load_rgb(path: str | Path) -> Image.Image:
    img = Image.open(path)
    if img.mode != "RGB":
        img = img.convert("RGB")
    return img


def cover(img: Image.Image, w: int, h: int, resample=Image.LANCZOS) -> Image.Image:
    """アスペクトを保ったまま w×h を覆うように拡縮し、中央でクロップ。"""
    ratio = max(w / img.width, h / img.height)
    nw, nh = max(w, math.ceil(img.width * ratio)), max(h, math.ceil(img.height * ratio))
    img = img.resize((nw, nh), resample)
    left, top = (nw - w) // 2, (nh - h) // 2
    return img.crop((left, top, left + w, top + h))


def blurred_backdrop(img: Image.Image, w: int, h: int, blur: int = 42, darken: float = 0.45) -> Image.Image:
    """ぼかし＋暗転した背景板。"""
    small = cover(img, w // 4, h // 4, resample=Image.BILINEAR)
    small = small.filter(ImageFilter.GaussianBlur(blur / 4))
    bg = small.resize((w, h), Image.BILINEAR)
    if darken > 0:
        shade = Image.new("RGB", (w, h), (0, 0, 0))
        bg = Image.blend(bg, shade, darken)
    return bg


def rounded_mask(size: tuple[int, int], radius: int) -> Image.Image:
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    return mask


def paste_card(base: Image.Image, card: Image.Image, xy: tuple[int, int],
               radius: int = 28, shadow: int = 40, shadow_alpha: int = 150) -> None:
    """角丸＋ドロップシャドウ付きで画像を貼る。base をその場で書き換える。"""
    x, y = xy
    if base.mode == "RGBA" and card.mode != "RGBA":
        card = card.convert("RGBA")
    mask = rounded_mask(card.size, radius)
    if shadow > 0:
        pad = shadow * 2
        sh = Image.new("RGBA", (card.width + pad * 2, card.height + pad * 2), (0, 0, 0, 0))
        sh.paste((0, 0, 0, shadow_alpha), (pad, pad + shadow // 3), mask)
        sh = sh.filter(ImageFilter.GaussianBlur(shadow / 1.6))
        base.paste(sh, (x - pad, y - pad), sh)
    base.paste(card, (x, y), mask)


_scrim_cache: dict[tuple, Image.Image] = {}


def scrim(size: tuple[int, int], top_alpha: int = 0, bottom_alpha: int = 235,
          start: float = 0.32) -> Image.Image:
    """下に向かって黒くなるグラデーション（RGBA）。テキストの可読性用。"""
    key = (size, top_alpha, bottom_alpha, start)
    if key in _scrim_cache:
        return _scrim_cache[key]
    w, h = size
    grad = Image.new("L", (1, h))
    px = grad.load()
    for y in range(h):
        p = (y / h - start) / max(1e-6, 1 - start)
        p = min(1.0, max(0.0, p))
        px[0, y] = int(top_alpha + (bottom_alpha - top_alpha) * (p ** 1.5))
    alpha = grad.resize((w, h))
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    layer.putalpha(alpha)
    _scrim_cache[key] = layer
    return layer


def hex_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


# --- テキスト描画 ---------------------------------------------------------

def draw_lines(draw: ImageDraw.ImageDraw, lines: Sequence[str], font: ImageFont.FreeTypeFont,
               xy: tuple[int, int], fill=(255, 255, 255, 255), line_gap: float = 1.28,
               align: str = "left", box_width: int | None = None,
               shadow: tuple[int, int, int, int] | None = (0, 0, 0, 170),
               shadow_offset: int = 3) -> int:
    """複数行を描画し、次の y 座標を返す。"""
    x, y = xy
    step = int(font.size * line_gap)
    for line in (sanitize(l) for l in lines):
        lx = x
        if align != "left" and box_width:
            width = font.getlength(line)
            lx = x + (box_width - width) / 2 if align == "center" else x + (box_width - width)
        if shadow:
            draw.text((lx + shadow_offset, y + shadow_offset), line, font=font, fill=shadow)
        draw.text((lx, y), line, font=font, fill=fill)
        y += step
    return y


def draw_pill(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont,
              xy: tuple[int, int], fg=(20, 20, 22, 255), bg=(255, 201, 74, 255),
              pad_x: int = 26, pad_y: int = 12) -> tuple[int, int]:
    """角丸バッジを描き、(右端 x, 下端 y) を返す。"""
    x, y = xy
    text = sanitize(text)
    tw = font.getlength(text)
    th = font.size
    w, h = int(tw + pad_x * 2), int(th + pad_y * 2)
    draw.rounded_rectangle((x, y, x + w, y + h), radius=h // 2, fill=bg)
    draw.text((x + pad_x, y + pad_y - font.size * 0.08), text, font=font, fill=fg)
    return x + w, y + h


# --- アニメーション -------------------------------------------------------

def ease_out(p: float) -> float:
    return 1 - (1 - min(1.0, max(0.0, p))) ** 3


def ken_burns(image: Image.Image, size: tuple[int, int], zoom: tuple[float, float] = (1.0, 1.14),
              focus_from: tuple[float, float] = (0.5, 0.5),
              focus_to: tuple[float, float] = (0.5, 0.5),
              duration: float = 5.0) -> Callable[[float], Image.Image]:
    """ゆっくり寄る/引くカメラワークのフレーム生成関数を返す。"""
    w, h = size
    s = max(zoom) * 1.02
    base = cover(image, int(w * s), int(h * s))
    bw, bh = base.size

    def frame(t: float) -> Image.Image:
        p = min(1.0, max(0.0, t / duration))
        f = zoom[0] + (zoom[1] - zoom[0]) * p
        f = max(1.0, min(s, f))
        cw, ch = bw / f, bh / f
        cx = focus_from[0] + (focus_to[0] - focus_from[0]) * p
        cy = focus_from[1] + (focus_to[1] - focus_from[1]) * p
        left = min(max(cx * bw - cw / 2, 0), bw - cw)
        top = min(max(cy * bh - ch / 2, 0), bh - ch)
        return base.resize((w, h), Image.BILINEAR, box=(left, top, left + cw, top + ch))

    return frame


def apply_overlay(base: Image.Image, overlay: Image.Image, t: float,
                  in_dur: float = 0.45, rise: int = 46) -> Image.Image:
    """オーバーレイをフェード＋せり上がりで合成する。"""
    p = ease_out(t / in_dur) if in_dur > 0 else 1.0
    if p >= 1.0:
        base.paste(overlay, (0, 0), overlay)
        return base
    dy = int(rise * (1 - p))
    alpha = overlay.getchannel("A").point(lambda a: int(a * p))
    ov = overlay.copy()
    ov.putalpha(alpha)
    base.paste(ov, (0, dy), ov)
    return base


# --- タイムライン ---------------------------------------------------------

@dataclass
class Scene:
    duration: float
    frame: Callable[[float], Image.Image]


def timeline_frames(scenes: Sequence[Scene], fps: int, crossfade: float) -> Iterable[Image.Image]:
    if not scenes:
        raise ValueError("シーンが空です")
    xf = min(crossfade, min(s.duration for s in scenes) / 2)
    starts: list[float] = []
    cursor = 0.0
    for scene in scenes:
        starts.append(cursor)
        cursor += scene.duration - xf
    total = cursor + xf

    n = int(round(total * fps))
    for i in range(n):
        t = i / fps
        active = [(j, t - starts[j]) for j in range(len(scenes))
                  if 0 <= t - starts[j] < scenes[j].duration]
        if not active:
            active = [(len(scenes) - 1, scenes[-1].duration - 1e-3)]
        if len(active) == 1 or xf <= 0:
            j, lt = active[0]
            yield scenes[j].frame(min(lt, scenes[j].duration - 1e-3))
        else:
            (j0, lt0), (j1, lt1) = active[0], active[1]
            a = min(1.0, max(0.0, lt1 / xf))
            f0 = scenes[j0].frame(min(lt0, scenes[j0].duration - 1e-3))
            f1 = scenes[j1].frame(min(lt1, scenes[j1].duration - 1e-3))
            yield Image.blend(f0, f1, a)


def total_duration(scenes: Sequence[Scene], crossfade: float) -> float:
    xf = min(crossfade, min(s.duration for s in scenes) / 2)
    return sum(s.duration for s in scenes) - xf * (len(scenes) - 1)


def encode(scenes: Sequence[Scene], out_path: Path, cfg: dict, bgm: Path | None = None,
           progress: bool = True) -> Path:
    v = cfg["video"]
    w, h, fps = v["width"], v["height"], v["fps"]
    xf = v.get("crossfade", 0.3)
    duration = total_duration(scenes, xf)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        ffmpeg_path(), "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
    ]
    if bgm and Path(bgm).exists():
        fade_start = max(0.0, duration - 1.6)
        gain = float(v.get("bgm_volume", 0.55))
        cmd += [
            "-stream_loop", "-1", "-i", str(bgm),
            "-filter_complex",
            f"[1:a]volume={gain},afade=t=in:st=0:d=1.2,afade=t=out:st={fade_start:.2f}:d=1.6[a]",
            "-map", "0:v", "-map", "[a]",
        ]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-map", "0:v", "-map", "1:a"]

    cmd += [
        "-c:v", "libx264", "-preset", "medium", "-profile:v", "high", "-level", "4.1",
        "-pix_fmt", "yuv420p", "-b:v", v.get("bitrate", "8M"), "-maxrate", v.get("bitrate", "8M"),
        "-bufsize", "16M", "-g", str(fps * 2),
        "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
        "-t", f"{duration:.3f}", "-movflags", "+faststart",
        str(out_path),
    ]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    total_frames = int(round(duration * fps))
    try:
        for i, frame in enumerate(timeline_frames(scenes, fps, xf)):
            if frame.mode != "RGB":
                frame = frame.convert("RGB")
            proc.stdin.write(frame.tobytes())
            if progress and i % fps == 0:
                pct = 100 * i / max(1, total_frames)
                print(f"\r  レンダリング {pct:5.1f}%  ({i}/{total_frames}f)", end="", file=sys.stderr)
    finally:
        proc.stdin.close()
        code = proc.wait()
    if progress:
        print(f"\r  レンダリング 100.0%  ({total_frames}/{total_frames}f)", file=sys.stderr)
    if code != 0:
        raise SystemExit(f"ffmpeg が失敗しました (exit {code})")
    return out_path


# 紹介文に出てくる言葉から曲の雰囲気を選ぶ（上から順に判定）。
# ファイル名がこのキーを含む曲が使われる（例: suspense.mp3）。
BGM_MOODS: list[tuple[str, tuple[str, ...]]] = [
    ("suspense", ("サスペンス", "伏線", "怖", "恐", "殺", "犯人", "謎", "衝撃", "ひっくり返", "裏返",
                  "スリル", "息が", "息をつけ", "緊張", "狂気", "ホラー", "騙", "トリック", "消えて")),
    ("emotional", ("泣", "涙", "切な", "別れ", "孤独", "亡き", "痛", "沁", "失", "最後に選んだ")),
    ("warm", ("恋", "愛", "優し", "温", "家族", "クリスマス", "ラブ", "笑顔", "かわいい")),
    ("inspiring", ("前向き", "勇気", "元気", "背中", "一歩", "人生", "夢", "希望", "スカッと", "熱く",
                   "かっこいい", "冒険", "ワクワク", "高揚")),
]


def pick_bgm(root: Path, text: str = "") -> Path | None:
    """assets/bgm/ から1曲選ぶ。紹介文の雰囲気に合う曲を優先し、無ければ日替わり。"""
    import datetime
    folder = root / "assets" / "bgm"
    if not folder.is_dir():
        return None
    tracks = sorted(p for p in folder.iterdir()
                    if p.suffix.lower() in {".mp3", ".m4a", ".wav", ".aac", ".ogg"})
    # 本物の曲がそろっていれば、合成した仮の音源（placeholder-*）は使わない
    real = [p for p in tracks if not p.name.startswith("placeholder")]
    tracks = real or tracks
    if not tracks:
        return None
    for mood, words in BGM_MOODS:
        if any(w in text for w in words):
            match = [p for p in tracks if mood in p.stem]
            if match:
                return match[datetime.date.today().toordinal() % len(match)]
    # 判定できないときは、サスペンス以外から日替わりで（明るすぎず暗すぎない曲に寄せる）
    calm = [p for p in tracks if "suspense" not in p.stem] or tracks
    return calm[datetime.date.today().toordinal() % len(calm)]
