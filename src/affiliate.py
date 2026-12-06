"""アフィリエイトリンクの組み立て。

作品ごとの商品ページを探すAPIは使わず、各ショップ公式の「検索結果リンク」に
自分のIDを付ける方式にしている。作品名さえあれば自動で作れて、
配信終了や品切れで商品ページが消えてもリンク切れにならない。
"""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote, quote_plus

from .movies import Movie


@dataclass
class Link:
    shop: str     # "amazon" / "rakuten"
    label: str    # ボタンの文言
    url: str
    short: str = ""  # 5選のように横に並べるときの短い文言


def _cfg(cfg: dict) -> dict:
    return cfg.get("affiliate") or {}


def enabled(cfg: dict) -> bool:
    a = _cfg(cfg)
    return bool((a.get("amazon_tag") or "").strip() or (a.get("rakuten_id") or "").strip())


def links_for(movie: Movie, cfg: dict) -> list[Link]:
    a = _cfg(cfg)
    links: list[Link] = []
    q = movie.title

    tag = (a.get("amazon_tag") or "").strip()
    if tag:
        base = "https://www.amazon.co.jp/s"
        links.append(Link("amazon", "Prime Video で探す",
                          f"{base}?k={quote_plus(q)}&i=instant-video&tag={quote(tag)}",
                          "Prime Video"))
        links.append(Link("amazon", "DVD・Blu-ray（Amazon）",
                          f"{base}?k={quote_plus(q)}&i=dvd&tag={quote(tag)}", "Amazon DVD"))

    rid = (a.get("rakuten_id") or "").strip()
    if rid:
        target = f"https://search.rakuten.co.jp/search/mall/{quote(q + ' DVD')}/"
        links.append(Link("rakuten", "楽天で探す",
                          f"https://hb.afl.rakuten.co.jp/hgc/{rid}/?pc={quote(target, safe='')}"
                          f"&m={quote(target, safe='')}&link_type=text", "楽天"))
    return links
