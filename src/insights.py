"""投稿ごとの閲覧データ（Instagram インサイト）を集めて保存する。

リポジトリは公開なので、数字は TOKEN_KEY で暗号化して data/insights.csv.enc に置く。
集計は `python -m src.main stats` で見る（作品・曜日・時間帯ごとの伸び方を比べて、
投稿内容や時刻の改善に使う）。
"""
from __future__ import annotations

import csv
import datetime
import io
import os
import subprocess

import requests

from .config import ROOT

ENC = ROOT / "data" / "insights.csv.enc"
METRICS = ["views", "reach", "likes", "comments", "shares", "saved", "total_interactions",
           "ig_reels_avg_watch_time"]
FIELDS = ["media_id", "posted_at", "type", "first_line", "permalink", "collected_at",
          "followers"] + METRICS
JST = datetime.timezone(datetime.timedelta(hours=9))


def _openssl(args: list[str], data: str | None = None) -> str:
    out = subprocess.run(["openssl", "enc", *args, "-aes-256-cbc", "-pbkdf2", "-iter", "200000",
                          "-a", "-A", "-pass", "env:TOKEN_KEY"],
                         input=data, capture_output=True, text=True, encoding="utf-8",
                         check=True, timeout=60)
    return out.stdout


def load() -> list[dict]:
    if not ENC.exists():
        return []
    text = _openssl(["-d", "-in", str(ENC)])
    return list(csv.DictReader(io.StringIO(text)))


def save(rows: list[dict]) -> None:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS, extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    ENC.write_text(_openssl(["-salt"], buf.getvalue()), encoding="utf-8")


def collect(cfg: dict) -> list[dict]:
    """全投稿の最新の数字を取り直して保存する（同じ投稿は上書き）。"""
    base = f"https://graph.facebook.com/{cfg['publish']['graph_version']}"
    uid, tok = os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"]
    followers = requests.get(f"{base}/{uid}", params={"fields": "followers_count", "access_token": tok},
                             timeout=30).json().get("followers_count", "")
    media, url = [], f"{base}/{uid}/media"
    params = {"fields": "id,timestamp,media_product_type,caption,permalink", "limit": 50,
              "access_token": tok}
    while url:
        page = requests.get(url, params=params, timeout=60).json()
        media += page.get("data", [])
        url, params = page.get("paging", {}).get("next"), None

    now = datetime.datetime.now(JST).isoformat(timespec="minutes")
    rows = {r["media_id"]: r for r in load()}
    for m in media:
        metrics = METRICS if m.get("media_product_type") == "REELS" else [x for x in METRICS if not x.startswith("ig_reels")]
        r = requests.get(f"{base}/{m['id']}/insights",
                         params={"metric": ",".join(metrics), "access_token": tok}, timeout=60)
        values = {x["name"]: x["values"][0]["value"] for x in r.json().get("data", [])} if r.ok else {}
        rows[m["id"]] = {
            "media_id": m["id"], "posted_at": m.get("timestamp", ""), "type": m.get("media_product_type", ""),
            "first_line": ((m.get("caption") or "").splitlines() or [""])[0][:60],
            "permalink": m.get("permalink", ""), "collected_at": now, "followers": followers, **values,
        }
    out = sorted(rows.values(), key=lambda r: r["posted_at"], reverse=True)
    save(out)
    return out


def summary(rows: list[dict], limit: int = 15) -> str:
    def n(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return 0.0
    lines = [f"{'投稿日(JST)':<17}{'再生':>6}{'リーチ':>6}{'保存':>5}{'共有':>5}{'いいね':>6}{'平均視聴秒':>8}  1行目"]
    for r in rows[:limit]:
        t = r["posted_at"]
        try:
            t = datetime.datetime.fromisoformat(t.replace("+0000", "+00:00")).astimezone(JST).strftime("%m/%d(%a) %H:%M")
        except ValueError:
            pass
        lines.append(f"{t:<17}{n(r.get('views')):>6.0f}{n(r.get('reach')):>6.0f}{n(r.get('saved')):>5.0f}"
                     f"{n(r.get('shares')):>5.0f}{n(r.get('likes')):>6.0f}{n(r.get('ig_reels_avg_watch_time'))/1000:>8.1f}  "
                     f"{r.get('first_line', '')[:28]}")
    if rows:
        lines.append(f"\nフォロワー: {rows[0].get('followers')}（{rows[0].get('collected_at')} 時点）")
        lines.append("\n" + compare(rows))
    return "\n".join(lines)


def _group_of(row: dict, formats: dict[str, str]) -> str:
    fmt = formats.get(row.get("permalink", ""))
    if fmt:
        return fmt
    if (row.get("posted_at") or "") < "2026-12-01":
        return "手動投稿（〜2026/7）"
    return "自動 v1（〜12/14）"


def compare(rows: list[dict]) -> str:
    """動画の型ごとの平均（改善の前後比較）。型は data/posts.json の format。"""
    from . import posts
    formats = {v.get("ig", ""): v.get("format", "") for v in posts.load().values() if v.get("ig")}
    groups: dict[str, list[dict]] = {}
    for r in rows:
        groups.setdefault(_group_of(r, formats), []).append(r)

    def avg(rs, key, scale=1.0):
        vals = [float(r.get(key) or 0) / scale for r in rs]
        return sum(vals) / len(vals) if vals else 0.0

    out = [f"{'型':<22}{'本数':>4}{'平均再生':>8}{'平均リーチ':>8}{'平均いいね':>8}{'平均視聴秒':>8}"]
    for name, rs in groups.items():
        out.append(f"{name:<22}{len(rs):>4}{avg(rs, 'views'):>8.1f}{avg(rs, 'reach'):>8.1f}"
                   f"{avg(rs, 'likes'):>8.1f}{avg(rs, 'ig_reels_avg_watch_time', 1000):>8.1f}")
    return "\n".join(out)
