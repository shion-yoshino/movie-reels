"""投稿キャプションの組み立て。本文はすべて CSV に書いたあなた自身の文章。

フィードでは最初の1〜2行しか表示されないので、1行目に掴みの一言を置き、
作品名はその次に出す（このアカウントが以前から使っていた書き方）。
Instagram の検索はキャプションの言葉も拾うので、作品名・年・監督も本文に入れる。
コメントは表示を伸ばす大きな要素なので、答えやすい質問で締める。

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


def _cap(cfg: dict, key: str, default: str) -> str:
    return (cfg.get("caption") or {}).get(key, default)


def single(movie: Movie, cfg: dict) -> str:
    title_line = f"🎬『{movie.title}』"
    if movie.meta_line:
        title_line += f"（{movie.meta_line.replace('　/　', '／')}）"

    # 1行目に作品名を入れる（一覧で何の映画か分かる・Instagram 内の検索にも掛かる）
    hook = movie.hook or movie.comment
    first = f"{_pr(cfg)}『{movie.title}』{hook}" if hook else f"{_pr(cfg)}『{movie.title}』"
    lines = [first, "", title_line, ""]
    if movie.comment and movie.comment != movie.hook:
        lines += [movie.comment, ""]
    if movie.extra:
        lines += [f"👉 {movie.extra}", ""]
    lines += [_cap(cfg, "question_single", "観たことある？感想をコメントで教えてください🎬"), ""]
    lines += _link_line(cfg)
    lines += [_cap(cfg, "save_line", "保存しておくと、観たくなったときにすぐ見返せます📌"), "",
              _tags(cfg, "hashtags")]
    return _clip("\n".join(lines))


def top5(theme: str, items: list[Movie], cfg: dict, tags_key: str = "hashtags_saturday") -> str:
    lines = [f"{_pr(cfg)}{theme}", ""]
    for i, movie in enumerate(items, start=1):
        head = f"{i}. 『{movie.title}』"
        if movie.year:
            head += f"（{movie.year}）"
        lines.append(head)
        if movie.comment:
            lines.append(f"　 {movie.comment}")
    lines += ["", _cap(cfg, "question_top5", "あなたの1位はどれ？コメントで教えてください🎬"), ""]
    lines += _link_line(cfg)
    lines += [_cap(cfg, "save_line", "保存しておくと、観たくなったときにすぐ見返せます📌"), "",
              _tags(cfg, tags_key)]
    return _clip("\n".join(lines))
