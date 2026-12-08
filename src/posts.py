"""投稿の記録（Instagram のリールURL・YouTube の動画ID・カバー画像）。

ブログ記事から「リールを見る」「YouTube で見る」へリンクするために使う。
data/posts.json に、作品キー（または 5選の batch）ごとに保存する。
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from .config import ROOT

PATH = ROOT / "data" / "posts.json"
IMG_DIR = ROOT / "docs" / "img"


def load() -> dict:
    if not PATH.exists():
        return {}
    return json.loads(PATH.read_text(encoding="utf-8"))


def update(key: str, **fields) -> None:
    data = load()
    data.setdefault(key, {}).update({k: v for k, v in fields.items() if v})
    PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")


def save_cover(src: Path, page_id: str) -> str:
    """カバー画像をブログ用に docs/img/ へコピーし、サイト内のパスを返す。"""
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    dst = IMG_DIR / f"{page_id}.jpg"
    shutil.copyfile(src, dst)
    return f"img/{dst.name}"
