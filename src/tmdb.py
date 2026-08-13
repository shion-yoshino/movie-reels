"""TMDB からの作品メタデータ・画像取得（ローカルキャッシュ付き）。"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from pathlib import Path

import requests

from .config import ROOT

API = "https://api.themoviedb.org/3"
CACHE = ROOT / "cache"
TIMEOUT = 20


@dataclass
class Movie:
    tmdb_id: int
    title: str
    original_title: str
    year: str
    tagline: str
    overview: str
    rating: float
    runtime: int
    genres: list[str]
    director: str
    cast: list[str] = field(default_factory=list)
    poster_url: str | None = None
    backdrop_url: str | None = None

    @property
    def rating_text(self) -> str:
        return f"{self.rating:.1f}" if self.rating else "—"

    @property
    def runtime_text(self) -> str:
        if not self.runtime:
            return ""
        return f"{self.runtime // 60}時間{self.runtime % 60:02d}分" if self.runtime >= 60 else f"{self.runtime}分"


def _key() -> str:
    key = os.environ.get("TMDB_API_KEY", "").strip()
    if not key:
        raise SystemExit("TMDB_API_KEY が未設定です（.env または GitHub Secrets）。")
    return key


def _get(path: str, **params) -> dict:
    params["api_key"] = _key()
    r = requests.get(f"{API}{path}", params=params, timeout=TIMEOUT)
    if r.status_code == 404:
        raise LookupError(f"TMDB に見つかりません: {path}")
    r.raise_for_status()
    return r.json()


def search(title: str, language: str, year: str | None = None) -> int:
    params = {"query": title, "language": language, "include_adult": "false"}
    if year:
        params["primary_release_year"] = year
    data = _get("/search/movie", **params)
    results = data.get("results") or []
    if not results:
        # 日本語でヒットしない場合は英語でも試す
        data = _get("/search/movie", query=title, language="en-US", include_adult="false")
        results = data.get("results") or []
    if not results:
        raise LookupError(f"TMDB で見つかりませんでした: 「{title}」")
    # 人気順で最有力を採用
    results.sort(key=lambda m: m.get("popularity", 0), reverse=True)
    return int(results[0]["id"])


def _pick_image(images: list[dict], prefer_lang: list[str]) -> str | None:
    if not images:
        return None
    def score(img: dict) -> tuple:
        lang = img.get("iso_639_1")
        try:
            rank = prefer_lang.index(lang) if lang in prefer_lang else len(prefer_lang)
        except ValueError:
            rank = len(prefer_lang)
        return (rank, -img.get("vote_average", 0), -img.get("width", 0))
    return sorted(images, key=score)[0]["file_path"]


def fetch(tmdb_id: int, cfg: dict) -> Movie:
    lang = cfg["tmdb"]["language"]
    base = cfg["tmdb"]["image_base"]
    data = _get(
        f"/movie/{tmdb_id}",
        language=lang,
        append_to_response="credits,images",
        include_image_language="ja,en,null",
    )

    if not (data.get("overview") or "").strip():
        en = _get(f"/movie/{tmdb_id}", language="en-US")
        data["overview"] = en.get("overview") or ""
        data["tagline"] = data.get("tagline") or en.get("tagline") or ""

    credits = data.get("credits") or {}
    director = next(
        (c["name"] for c in credits.get("crew", []) if c.get("job") == "Director"), ""
    )
    cast = [c["name"] for c in (credits.get("cast") or [])[:3]]

    images = data.get("images") or {}
    poster = _pick_image(images.get("posters") or [], ["ja", "en", None]) or data.get("poster_path")
    backdrop = _pick_image(images.get("backdrops") or [], [None, "en", "ja"]) or data.get("backdrop_path")

    return Movie(
        tmdb_id=tmdb_id,
        title=data.get("title") or data.get("original_title") or "",
        original_title=data.get("original_title") or "",
        year=(data.get("release_date") or "")[:4],
        tagline=(data.get("tagline") or "").strip(),
        overview=(data.get("overview") or "").strip(),
        rating=float(data.get("vote_average") or 0),
        runtime=int(data.get("runtime") or 0),
        genres=[g["name"] for g in (data.get("genres") or [])][:3],
        director=director,
        cast=cast,
        poster_url=f"{base}{poster}" if poster else None,
        backdrop_url=f"{base}{backdrop}" if backdrop else None,
    )


def download(url: str) -> Path:
    """画像を cache/ に落として、そのパスを返す。"""
    CACHE.mkdir(exist_ok=True)
    name = hashlib.sha1(url.encode()).hexdigest()[:20] + Path(url).suffix
    path = CACHE / name
    if path.exists() and path.stat().st_size > 0:
        return path
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    path.write_bytes(r.content)
    return path


def resolve(title: str, tmdb_id: str | int | None, cfg: dict) -> Movie:
    """CSV の 1 行（タイトル or tmdb_id）から Movie を得る。"""
    if tmdb_id not in (None, "", "0"):
        return fetch(int(tmdb_id), cfg)
    if not (title or "").strip():
        raise SystemExit("title か tmdb_id のどちらかが必要です。")
    return fetch(search(title, cfg["tmdb"]["language"]), cfg)
