"""Instagram Graph API（Content Publishing API）でリールを投稿する。"""
from __future__ import annotations

import os
import time

import requests

TIMEOUT = 60


class PublishError(RuntimeError):
    pass


def _base(cfg: dict) -> str:
    return f"https://graph.facebook.com/{cfg['publish']['graph_version']}"


def _creds() -> tuple[str, str]:
    user_id = os.environ.get("IG_USER_ID", "").strip()
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not user_id or not token:
        raise SystemExit("IG_USER_ID / IG_ACCESS_TOKEN が未設定です（.env または GitHub Secrets）。")
    return user_id, token


def _raise(resp: requests.Response) -> None:
    try:
        err = resp.json().get("error", {})
        raise PublishError(
            f"Graph API エラー {resp.status_code}: {err.get('message')} "
            f"(type={err.get('type')} code={err.get('code')} subcode={err.get('error_subcode')})"
        )
    except ValueError:
        raise PublishError(f"Graph API エラー {resp.status_code}: {resp.text[:400]}")


def whoami(cfg: dict) -> dict:
    """トークンとアカウントIDの疎通確認。"""
    user_id, token = _creds()
    # account_type は Instagram Login ルート専用のフィールドで、
    # Facebook Login ルートの IG User オブジェクトには存在しない
    r = requests.get(f"{_base(cfg)}/{user_id}",
                     params={"fields": "id,username,name,followers_count,media_count",
                             "access_token": token},
                     timeout=TIMEOUT)
    if not r.ok:
        _raise(r)
    return r.json()


def check_video_url(url: str) -> None:
    """Instagram 側から取得できる公開URLかを事前確認する。"""
    try:
        r = requests.head(url, timeout=30, allow_redirects=True)
        if r.status_code >= 400:
            r = requests.get(url, timeout=30, stream=True, allow_redirects=True)
    except requests.RequestException as e:
        raise PublishError(f"動画URLに到達できません: {url}\n{e}")
    if r.status_code >= 400:
        raise PublishError(f"動画URLが公開されていません（HTTP {r.status_code}）: {url}")


def publish_reel(video_url: str, caption: str, cfg: dict, cover_url: str | None = None) -> str:
    """コンテナ作成 → 処理待ち → 公開。投稿の media ID を返す。"""
    user_id, token = _creds()
    base = _base(cfg)
    pub = cfg["publish"]

    check_video_url(video_url)
    if cover_url:
        check_video_url(cover_url)

    payload = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "share_to_feed": "true" if pub.get("share_to_feed", True) else "false",
        "access_token": token,
    }
    if cover_url:
        payload["cover_url"] = cover_url

    r = requests.post(f"{base}/{user_id}/media", data=payload, timeout=TIMEOUT)
    if not r.ok:
        _raise(r)
    container = r.json()["id"]
    print(f"  コンテナ作成: {container}")

    deadline = time.time() + pub["poll_timeout_sec"]
    status = ""
    while time.time() < deadline:
        time.sleep(pub["poll_interval_sec"])
        s = requests.get(f"{base}/{container}",
                         params={"fields": "status_code,status", "access_token": token},
                         timeout=TIMEOUT)
        if not s.ok:
            _raise(s)
        data = s.json()
        status = data.get("status_code", "")
        print(f"  変換ステータス: {status}")
        if status == "FINISHED":
            break
        if status in {"ERROR", "EXPIRED"}:
            raise PublishError(f"動画の処理に失敗しました: {data.get('status')}")
    if status != "FINISHED":
        raise PublishError("動画の処理がタイムアウトしました。")

    r = requests.post(f"{base}/{user_id}/media_publish",
                      data={"creation_id": container, "access_token": token}, timeout=TIMEOUT)
    if not r.ok:
        _raise(r)
    media_id = r.json()["id"]
    print(f"  公開完了: media_id={media_id}")
    return media_id


def permalink(media_id: str, cfg: dict) -> str | None:
    _, token = _creds()
    r = requests.get(f"{_base(cfg)}/{media_id}",
                     params={"fields": "permalink", "access_token": token}, timeout=TIMEOUT)
    return r.json().get("permalink") if r.ok else None
