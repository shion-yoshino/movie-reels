"""YouTube ショートへの投稿（YouTube Data API v3）。

Instagram と同じ縦型動画をそのままショートとしてアップロードする。
認可は OAuth のリフレッシュトークンで行う（初回だけ `python -m src.main youtube-auth` で取得）。

必要な環境変数:
  YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import requests

from . import affiliate
from .movies import Movie

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
SCOPE = "https://www.googleapis.com/auth/youtube.upload"


def enabled() -> bool:
    return all(os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))


def _access_token() -> str:
    r = requests.post(TOKEN_URL, data={
        "client_id": os.environ["YT_CLIENT_ID"],
        "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"],
        "grant_type": "refresh_token",
    }, timeout=30)
    if not r.ok:
        raise RuntimeError(f"YouTube の認可に失敗しました: {r.text[:300]}")
    return r.json()["access_token"]


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def metadata_single(movie: Movie, cfg: dict) -> tuple[str, str, list[str]]:
    hook = movie.hook or movie.comment or "この1本、観たことある？"
    title = _clip(f"{hook}｜{movie.title} #shorts", 100)
    lines = [f"🎬『{movie.title}』" + (f"（{movie.meta_line.replace('　/　', '／')}）" if movie.meta_line else ""), ""]
    if movie.comment:
        lines += [movie.comment, ""]
    if movie.extra:
        lines += [f"👉 {movie.extra}", ""]
    lines += _shop_lines(movie, cfg)
    lines += _footer(cfg)
    tags = ["映画", "映画紹介", "おすすめ映画", "洋画", "名作映画", movie.title]
    return title, _clip("\n".join(lines), 4900), tags


def metadata_top5(theme: str, items: list[Movie], cfg: dict) -> tuple[str, str, list[str]]:
    n = len(items)
    title = _clip(f"{theme}【{n}選】 #shorts", 100)
    lines = [f"🎬 {theme}", ""]
    for i, m in enumerate(items, start=1):
        lines.append(f"{i}. 『{m.title}』" + (f"（{m.year}）" if m.year else ""))
        if m.comment:
            lines.append(f"　 {m.comment}")
    lines.append("")
    site = (cfg.get("affiliate") or {}).get("site_url")
    if affiliate.enabled(cfg) and site:
        lines += [f"▼ 紹介した作品の配信・購入リンク", site, ""]
    lines += _footer(cfg)
    tags = ["映画", f"映画{n}選", "おすすめ映画", "洋画", "名作映画"]
    return title, _clip("\n".join(lines), 4900), tags


def _shop_lines(movie: Movie, cfg: dict) -> list[str]:
    if not affiliate.enabled(cfg):
        return []
    out = ["▼ 配信・購入リンク"]
    for link in affiliate.links_for(movie, cfg):
        out.append(f"{link.label}: {link.url}")
    site = (cfg.get("affiliate") or {}).get("site_url")
    if site:
        out.append(f"紹介した映画のリンク集: {site}")
    return out + [""]


def _footer(cfg: dict) -> list[str]:
    out = ["観たことある？感想をコメントで教えてください🎬", ""]
    if affiliate.enabled(cfg):
        out.append("※このチャンネルはアフィリエイト広告（Amazonアソシエイト・楽天アフィリエイト）を利用しています。")
    handle = (cfg.get("brand") or {}).get("handle", "").lstrip("@")
    if handle:
        out.append(f"Instagram: https://www.instagram.com/{handle}/")
    return out + ["", "#映画 #映画紹介 #おすすめ映画 #shorts"]


def upload(video: Path, title: str, description: str, tags: list[str],
           privacy: str = "public") -> str:
    """再開可能アップロードで動画を送り、動画IDを返す。"""
    token = _access_token()
    body = {
        "snippet": {"title": title, "description": description, "tags": tags,
                    "categoryId": "1", "defaultLanguage": "ja", "defaultAudioLanguage": "ja"},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": False},
    }
    size = video.stat().st_size
    init = requests.post(f"{UPLOAD_URL}?uploadType=resumable&part=snippet,status",
                         headers={"Authorization": f"Bearer {token}",
                                  "Content-Type": "application/json; charset=UTF-8",
                                  "X-Upload-Content-Type": "video/mp4",
                                  "X-Upload-Content-Length": str(size)},
                         data=json.dumps(body), timeout=60)
    if not init.ok:
        raise RuntimeError(f"YouTube のアップロード準備に失敗しました: {init.status_code} {init.text[:300]}")
    with open(video, "rb") as f:
        r = requests.put(init.headers["Location"], data=f,
                         headers={"Authorization": f"Bearer {token}", "Content-Type": "video/mp4",
                                  "Content-Length": str(size)}, timeout=600)
    if not r.ok:
        raise RuntimeError(f"YouTube へのアップロードに失敗しました: {r.status_code} {r.text[:300]}")
    return r.json()["id"]


def authorize_interactively() -> str:
    """初回だけ手元で実行する。ブラウザで承認すると、リフレッシュトークンを返す。"""
    import http.server
    import threading
    import urllib.parse
    import webbrowser

    code_box: dict = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            code_box["code"] = (q.get("code") or [""])[0]
            code_box["error"] = (q.get("error") or [""])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            msg = "承認できました。このタブは閉じて構いません。" if code_box["code"] else "承認されませんでした。"
            self.wfile.write(f"<p style='font-size:20px'>{msg}</p>".encode("utf-8"))

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect = f"http://127.0.0.1:{server.server_port}/"
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": os.environ["YT_CLIENT_ID"], "redirect_uri": redirect, "response_type": "code",
        "scope": SCOPE, "access_type": "offline", "prompt": "consent",
    })
    threading.Thread(target=server.handle_request, daemon=True).start()
    print("ブラウザで承認してください:\n" + url)
    webbrowser.open(url)
    import time
    for _ in range(600):
        if "code" in code_box:
            break
        time.sleep(1)
    server.server_close()
    if not code_box.get("code"):
        raise SystemExit(f"承認が完了しませんでした: {code_box.get('error') or 'タイムアウト'}")
    r = requests.post(TOKEN_URL, data={
        "code": code_box["code"], "client_id": os.environ["YT_CLIENT_ID"],
        "client_secret": os.environ["YT_CLIENT_SECRET"], "redirect_uri": redirect,
        "grant_type": "authorization_code",
    }, timeout=30)
    if not r.ok or "refresh_token" not in r.json():
        raise SystemExit(f"トークンの取得に失敗しました: {r.text[:300]}")
    return r.json()["refresh_token"]
