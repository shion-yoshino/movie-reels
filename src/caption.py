"""投稿キャプションの組み立て。本文はすべて CSV に書いたあなた自身の文章。

アフィリエイトが有効なとき（config.json の affiliate に ID があるとき）は、
景品表示法のステマ規制に対応するため冒頭に PR 表記を付け、
リンク集（プロフィールのリンク先）への案内を入れる。
"""
from __future__ import annotations

from . import affiliate
from .movies import Movie

LIMIT = 2200  # Instagram のキャプション上限


def _clip(text: str, limit: int = LIMIT) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _tags(cfg: dict, key: str) -> str:
    return " ".join(cfg["caption"][key])


def _pr(cfg: dict) -> str:
    return (cfg.get("affiliate") or {}).get("caption_pr_prefix", "【PR】") if affiliate.enabled(cfg) else ""


def _link_line(cfg: dict) -> list[str]:
    if not affiliate.enabled(cfg):
        return []
    line = (cfg.get("affiliate") or {}).get("caption_link_line", "")
    return [line] if line else []


def single(movie: Movie, cfg: dict) -> str:
    lines = [f"{_pr(cfg)}🎬『{movie.title}』"]
    if movie.meta_line:
        lines.append(movie.meta_line.replace("　/　", "　"))
    lines.append("")
    if movie.hook:
        lines += [movie.hook, ""]
    if movie.comment:
        lines += [movie.comment, ""]
    if movie.extra:
        lines += [movie.extra, ""]
    lines += _link_line(cfg)
    lines += ["観た人は感想をコメントで教えて！", "保存して観たいリストに📌", "",
              _tags(cfg, "hashtags")]
    return _clip("\n".join(lines))


def top5(theme: str, items: list[Movie], cfg: dict) -> str:
    lines = [f"{_pr(cfg)}🎬 {theme}", ""]
    for i, movie in enumerate(items, start=1):
        head = f"{i}. 『{movie.title}』"
        if movie.year:
            head += f"({movie.year})"
        lines.append(head)
        if movie.comment:
            lines.append(f"　 {movie.comment}")
    lines.append("")
    lines += _link_line(cfg)
    lines += ["気になった作品はコメントで教えて！", "保存して週末のお供に📌", "",
              _tags(cfg, "hashtags_saturday")]
    return _clip("\n".join(lines))
