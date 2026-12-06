"""アフィリエイトリンクの組み立て。

基本は各ショップ公式の「検索結果リンク」に自分のIDを付ける方式。
作品名さえあれば自動で作れて、配信終了や品切れで商品ページが消えても
リンク切れにならない。

data/product_links.csv に特定の商品リンク（楽天の a.r10.to など）がある作品は、
楽天ボタンだけ検索ではなくその商品リンクを使う（以前 Linktree に手作業で
貼っていたリンクを引き継いだもの。新しく足すのも自由）。
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import quote, quote_plus

from .config import ROOT
from .movies import Movie

PRODUCT_CSV = ROOT / "data" / "product_links.csv"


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


def normalize(title: str) -> str:
    """表記ゆれ（全角/半角スペース、中黒の有無など）を吸収して突き合わせる。"""
    return re.sub(r"[\s　・･/／\-‐－:：]", "", title).lower()


@lru_cache(maxsize=1)
def products() -> list[dict]:
    if not PRODUCT_CSV.exists():
        return []
    with open(PRODUCT_CSV, encoding="utf-8-sig", newline="") as f:
        return [r for r in csv.DictReader(f) if (r.get("title") or "").strip() and r.get("url")]


def product_for(title: str) -> dict | None:
    key = normalize(title)
    return next((p for p in products() if normalize(p["title"]) == key), None)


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

    product = product_for(q)
    if product:
        fmt = (product.get("format") or "").strip() or "商品"
        links.append(Link("rakuten", f"楽天で {fmt} を見る", product["url"], f"楽天 {fmt}"))
    else:
        rid = (a.get("rakuten_id") or "").strip()
        if rid:
            target = f"https://search.rakuten.co.jp/search/mall/{quote(q + ' DVD')}/"
            links.append(Link("rakuten", "楽天で探す",
                              f"https://hb.afl.rakuten.co.jp/hgc/{rid}/?pc={quote(target, safe='')}"
                              f"&m={quote(target, safe='')}&link_type=text", "楽天"))
    return links
