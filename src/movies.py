"""作品情報。外部APIは使わず、CSV に書いた内容だけを使う。

権利面をクリアにするため、映像・画像・あらすじの引用を一切行わない。
表示される文章はすべてあなた自身が書いたものになる。
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass


@dataclass
class Movie:
    title: str
    year: str = ""
    director: str = ""
    hook: str = ""
    comment: str = ""
    extra: str = ""
    review: str = ""   # ブログ記事用の少し長めの紹介文（任意）
    motif: str = ""    # ポスターに描く作品の象徴（絵文字1文字。例：🥁）

    @property
    def meta_line(self) -> str:
        parts = [p for p in (self.year, self.director) if p]
        return "　/　".join(parts)

    @property
    def key(self) -> str:
        """配色を決めるためのキー。同じ作品なら常に同じ色になる。"""
        return f"{self.title}|{self.year}"

    @property
    def page_id(self) -> str:
        """ブログ記事のファイル名。日本語タイトルでも URL が崩れないよう ASCII にする。"""
        return f"{self.year or 'na'}-{hashlib.md5(self.key.encode('utf-8')).hexdigest()[:8]}"


def batch_page_id(batch: str) -> str:
    slug = re.sub(r"[^0-9A-Za-z-]+", "-", batch).strip("-")
    return f"list-{slug or hashlib.md5(batch.encode('utf-8')).hexdigest()[:8]}"


def _clean(value: str | None) -> str:
    return (value or "").strip()


def from_row(row: dict) -> Movie:
    title = _clean(row.get("title"))
    if not title:
        raise SystemExit("CSV に title が空の行があります。作品名を入れてください。")
    return Movie(
        title=title,
        year=_clean(row.get("year")),
        director=_clean(row.get("director")),
        hook=_clean(row.get("hook")),
        comment=_clean(row.get("comment")),
        extra=_clean(row.get("extra")),
        review=_clean(row.get("review")),
        motif=_clean(row.get("motif")),
    )
