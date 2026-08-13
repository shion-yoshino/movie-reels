"""投稿キャプションの組み立て。"""
from __future__ import annotations

from .tmdb import Movie

LIMIT = 2200  # Instagram のキャプション上限


def _clip(text: str, limit: int = LIMIT) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _tags(cfg: dict, key: str, extra: list[str] | None = None) -> str:
    tags = list(cfg["caption"][key])
    for tag in extra or []:
        tag = tag.strip()
        if not tag:
            continue
        tag = tag if tag.startswith("#") else "#" + tag
        if tag not in tags:
            tags.append(tag)
    return " ".join(tags)


def single(movie: Movie, comment: str, cfg: dict) -> str:
    lines = [f"🎬『{movie.title}』"]
    meta = "　".join(p for p in [movie.year, movie.runtime_text, " / ".join(movie.genres)] if p)
    if meta:
        lines.append(meta)
    if movie.rating:
        lines.append(f"TMDB評価 ★{movie.rating_text}")
    lines.append("")
    if comment.strip():
        lines += [comment.strip(), ""]
    if movie.overview:
        lines += [_clip(movie.overview, 400), ""]
    credits = []
    if movie.director:
        credits.append(f"監督: {movie.director}")
    if movie.cast:
        credits.append("出演: " + "、".join(movie.cast))
    if credits:
        lines += credits + [""]
    lines += ["保存して観たいリストに📌", "", _tags(cfg, "hashtags", movie.genres),
              "", cfg["caption"]["footer"]]
    return _clip("\n".join(lines))


def top5(theme: str, items: list[tuple[Movie, str]], cfg: dict) -> str:
    lines = [f"🎬 {theme}", ""]
    for i, (movie, note) in enumerate(items, start=1):
        lines.append(f"{i}. 『{movie.title}』({movie.year}) ★{movie.rating_text}")
        if note.strip():
            lines.append(f"　 {note.strip()}")
    lines += ["", "気になった作品はコメントで教えて！", "保存して週末のお供に📌", ""]
    lines += [_tags(cfg, "hashtags_saturday"), "", cfg["caption"]["footer"]]
    return _clip("\n".join(lines))
