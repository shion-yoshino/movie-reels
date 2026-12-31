"""CLI エントリポイント。

  python -m src.main check                       疎通・環境チェック
  python -m src.main build --mode weekday        リールを生成（キューは消費しない）
  python -m src.main build --mode saturday
  python -m src.main preview --title "タイトル" --comment "ひとこと"   1本だけ試作
  python -m src.main publish --video-url URL      生成済みリールを投稿してキューを消費
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
from pathlib import Path

from . import caption as caption_mod
from . import cover as cover_mod
from . import publish as publish_mod
from . import queue as queue_mod
from . import movies as movies_mod
from . import reels
from . import render as R
from .config import ROOT, load_config, load_dotenv

OUT = ROOT / "out"
MANIFEST = OUT / "manifest.json"

# Windows の既定は cp932 で、絵文字入りのキャプションを print できないため UTF-8 に固定する
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


def _stamp() -> str:
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


def _gh_output(**kv) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as f:
        for key, value in kv.items():
            f.write(f"{key}={value}\n")


def _slug(text: str) -> str:
    # GitHub Release は ASCII 以外のファイル名を勝手に置き換えるため、
    # 動画URLを確実に組み立てられるよう英数字だけにする（日本語タイトルは空になる）
    keep = [c if (c.isascii() and (c.isalnum() or c in "-_")) else "-" for c in text]
    slug = "-".join(part for part in "".join(keep).split("-") if part)
    return slug[:40] or "reel"


# --- コマンド -------------------------------------------------------------

def cmd_check(args: argparse.Namespace) -> int:
    cfg = load_config()
    print("ffmpeg      :", R.ffmpeg_path())
    from .config import resolve_fonts
    fonts = resolve_fonts(cfg)
    print("font(bold)  :", fonts["bold"][0])
    print("font(reg)   :", fonts["regular"][0])
    print("平日キュー残 :", queue_mod.weekday_remaining(), "件")
    print("土曜キュー残 :", queue_mod.saturday_remaining(), "バッチ")
    print("水曜3選の残 :", queue_mod.saturday_remaining(queue_mod.WEDNESDAY_CSV), "バッチ")

    bgm = R.pick_bgm(ROOT)
    print("BGM         :", bgm.name if bgm else "なし（無音トラックになります）")

    if os.environ.get("IG_USER_ID") and os.environ.get("IG_ACCESS_TOKEN"):
        try:
            me = publish_mod.whoami(cfg)
            print("Instagram   : OK -> @{} / 投稿数 {} / フォロワー {}".format(
                me.get("username"), me.get("media_count"), me.get("followers_count")))
        except Exception as e:  # noqa: BLE001
            print("Instagram   : NG ->", e)
            return 1
    else:
        print("Instagram   : IG_USER_ID / IG_ACCESS_TOKEN 未設定")
    return 0


def _build_weekday(cfg: dict, design: reels.Design) -> dict:
    index, row = queue_mod.next_weekday()
    movie = movies_mod.from_row(row)
    print(f"■ 平日リール: 『{movie.title}』({movie.year or '年不明'})")
    scenes = reels.build_single(movie, design)
    text = caption_mod.single(movie, cfg)
    from . import youtube
    yt_title, yt_desc, yt_tags = youtube.metadata_single(movie, cfg)
    return {"mode": "weekday", "queue_index": index, "title": movie.title,
            "scenes": scenes, "cover": cover_mod.single(movie, design),
            "caption": text, "slug": _slug(movie.title),
            "post_key": movie.key, "page_id": movie.page_id,
            "mood_text": " ".join([movie.title, movie.hook, movie.comment, movie.extra]),
            "youtube": {"title": yt_title, "description": yt_desc, "tags": yt_tags}}


LIST_SLOTS = {
    # mode: (キュー, 表示ラベルの config キー, ハッシュタグの config キー, 既定のテーマ)
    "saturday": (queue_mod.SATURDAY_CSV, "series_label_sat", "hashtags_saturday", "今週の5選"),
    "wednesday": (queue_mod.WEDNESDAY_CSV, "series_label_wed", "hashtags_wednesday", "水曜の3選"),
}


def _wednesday_list_ready(cfg: dict) -> bool:
    """水曜で、3選のキューに未投稿の分があるか（無ければ通常の1本紹介にする）。"""
    if not cfg.get("experiment", {}).get("wednesday_lists") or not queue_mod.is_wednesday():
        return False
    return queue_mod.saturday_remaining(queue_mod.WEDNESDAY_CSV) > 0


def _build_saturday(cfg: dict, design: reels.Design, mode: str = "saturday") -> dict:
    path, label_key, tags_key, default_theme = LIST_SLOTS[mode]
    label = cfg["brand"].get(label_key)
    batch, theme, rows = queue_mod.next_saturday(path, default_theme)
    print(f"■ {label}: {theme} (batch={batch})")
    items = []
    for row in rows:
        movie = movies_mod.from_row(row)
        print(f"   {row.get('rank')}位 『{movie.title}』({movie.year or '年不明'})")
        items.append(movie)
    scenes = reels.build_top5(theme, items, design, label=label)
    text = caption_mod.top5(theme, items, cfg, tags_key=tags_key)
    from . import youtube
    yt_title, yt_desc, yt_tags = youtube.metadata_top5(theme, items, cfg)
    return {"mode": mode, "batch": batch, "title": theme,
            "scenes": scenes, "cover": cover_mod.top5(theme, items, design, label=label),
            "caption": text, "slug": _slug(f"list-{batch}"),
            "post_key": f"batch:{batch}", "page_id": movies_mod.batch_page_id(batch),
            "mood_text": " ".join([theme] + [m.comment for m in items]),
            "youtube": {"title": yt_title, "description": yt_desc, "tags": yt_tags}}


def cmd_build(args: argparse.Namespace) -> int:
    if getattr(args, "skip_if_posted_today", False):
        if not queue_mod.is_posting_day(args.mode):
            print(f"■ 日本時間の今日は{args.mode}の投稿日ではないのでスキップします（遅れて動いた定期実行）")
            _gh_output(skip="true")
            return 0
        if queue_mod.posted_today(args.mode):
            print(f"■ 今日の{args.mode}投稿は済んでいるのでスキップします（予備の定期実行）")
            _gh_output(skip="true")
            return 0
    cfg = load_config()
    design = reels.Design(cfg)
    if args.mode == "weekday" and _wednesday_list_ready(cfg):
        args.mode = "wednesday"   # 水曜は平日の枠で3選を出す
    if args.mode == "weekday":
        plan = _build_weekday(cfg, design)
    else:
        plan = _build_saturday(cfg, design, args.mode)

    OUT.mkdir(exist_ok=True)
    name = f"{_stamp()}-{plan['mode']}-{plan['slug']}.mp4"
    video = OUT / name
    bgm = R.pick_bgm(ROOT, plan.get("mood_text", ""))
    print(f"  BGM: {bgm.name if bgm else '（なし・無音トラック）'}")
    R.encode(plan["scenes"], video, cfg, bgm=bgm)

    caption_path = video.with_suffix(".txt")
    caption_path.write_text(plan["caption"], encoding="utf-8")

    cover_path = video.with_suffix(".jpg")
    plan["cover"].save(cover_path, "JPEG", quality=92)

    manifest = {k: v for k, v in plan.items() if k not in ("scenes", "cover")}
    manifest["video"] = str(video)
    manifest["video_name"] = name
    manifest["cover_name"] = cover_path.name
    manifest["caption_file"] = str(caption_path)
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    size_mb = video.stat().st_size / 1e6
    print(f"✅ 生成: {video}  ({size_mb:.1f} MB)")
    print(f"   カバー画像: {cover_path}")
    print(f"   キャプション: {caption_path}")
    _gh_output(video_path=str(video), video_name=name, cover_path=str(cover_path),
               mode=plan["mode"], title=plan["title"])
    return 0


def cmd_preview(args: argparse.Namespace) -> int:
    cfg = load_config()
    design = reels.Design(cfg)
    movie = movies_mod.Movie(title=args.title, year=args.year or "",
                             director=args.director or "", hook=args.hook or "",
                             comment=args.comment or "", extra=args.extra or "")
    print(f"■ プレビュー: 『{movie.title}』({movie.year or '年不明'})")
    scenes = reels.build_single(movie, design)
    OUT.mkdir(exist_ok=True)
    video = OUT / f"preview-{_slug(movie.title)}.mp4"
    R.encode(scenes, video, cfg, bgm=R.pick_bgm(ROOT, " ".join([movie.title, movie.hook, movie.comment, movie.extra])))
    video.with_suffix(".txt").write_text(caption_mod.single(movie, cfg), encoding="utf-8")
    cover_mod.single(movie, design).save(video.with_suffix(".jpg"), "JPEG", quality=92)
    print(f"✅ 生成: {video}（カバー画像 .jpg も出力）")
    return 0


def _record_post(manifest: dict, **fields) -> None:
    """ブログ記事からリール/YouTube にリンクするため、投稿の記録とカバー画像を残す。

    ここで失敗しても投稿そのものとキューの記録は止めない（止めると二重投稿の原因になる）。
    """
    try:
        from . import posts
        key, page_id = manifest.get("post_key"), manifest.get("page_id")
        if not key:
            return
        cover = Path(manifest["video"]).with_suffix(".jpg")
        if page_id and cover.exists() and "ig" in fields:
            fields["img"] = posts.save_cover(cover, page_id)
            fields["posted_at"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            # どの動画の型で出したか（インサイトで改善前後を比べるため）
            fields["format"] = load_config().get("experiment", {}).get("format", "")
        posts.update(key, kind=manifest.get("mode"), page_id=page_id, **fields)
    except Exception as e:  # noqa: BLE001
        print(f"  ⚠ 投稿の記録に失敗しました（投稿自体は完了しています）: {e}")


def cmd_publish(args: argparse.Namespace) -> int:
    cfg = load_config()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    text = Path(manifest["caption_file"]).read_text(encoding="utf-8")

    url = args.video_url or (
        os.environ.get("PUBLIC_VIDEO_BASE_URL", "").rstrip("/") + "/" + manifest["video_name"]
        if os.environ.get("PUBLIC_VIDEO_BASE_URL") else None
    )
    if not url:
        raise SystemExit("--video-url か PUBLIC_VIDEO_BASE_URL が必要です。")

    cover_url = args.cover_url
    if not cover_url and os.environ.get("PUBLIC_VIDEO_BASE_URL") and manifest.get("cover_name"):
        cover_url = os.environ["PUBLIC_VIDEO_BASE_URL"].rstrip("/") + "/" + manifest["cover_name"]

    print(f"■ 投稿: {manifest['title']}")
    print(f"  動画URL: {url}")
    print(f"  カバーURL: {cover_url or '（なし：動画の最初のコマがサムネイルになります）'}")
    if args.dry_run:
        print("  --dry-run のため投稿しません。")
        print("--- キャプション ---")
        print(text)
        return 0

    media_id = publish_mod.publish_reel(url, text, cfg, cover_url=cover_url)
    link = publish_mod.permalink(media_id, cfg)
    _record_post(manifest, ig=link, ig_id=media_id)

    if manifest["mode"] == "weekday":
        queue_mod.mark_weekday(manifest["queue_index"], media_id)
        left = queue_mod.weekday_remaining()
        print(f"  平日キュー残り: {left} 件")
        if left <= 3:
            print("  ⚠ 平日キューが残りわずかです。data/queue.csv に追加してください。")
    else:
        path = LIST_SLOTS[manifest["mode"]][0]
        queue_mod.mark_saturday(manifest["batch"], media_id, path)
        left = queue_mod.saturday_remaining(path)
        print(f"  {path.name} の残り: {left} バッチ")
        if left <= 1:
            print(f"  ⚠ リストのキューが残りわずかです。data/{path.name} に追加してください。")

    print(f"✅ 投稿完了: {link or media_id}")
    _gh_output(media_id=media_id, permalink=link or "")
    return 0


def cmd_youtube_auth(args: argparse.Namespace) -> int:
    from . import youtube
    token = youtube.authorize_interactively()
    env = ROOT / ".env"
    lines = env.read_text(encoding="utf-8").splitlines() if env.exists() else []
    lines = [l for l in lines if not l.startswith("YT_REFRESH_TOKEN=")] + [f"YT_REFRESH_TOKEN={token}"]
    env.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("✅ YouTube の承認が完了し、.env に保存しました")
    return 0


def cmd_youtube_upload(args: argparse.Namespace) -> int:
    from . import youtube
    if not youtube.enabled():
        print("YouTube の認可情報が未設定のためスキップします")
        return 0
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    meta = manifest.get("youtube") or {}
    vid = youtube.upload(Path(manifest["video"]), meta["title"], meta["description"], meta.get("tags", []))
    print(f"✅ YouTube ショートに投稿: https://youtube.com/shorts/{vid}")
    _record_post(manifest, yt=vid)
    _gh_output(youtube_id=vid)
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    from . import insights
    rows = insights.collect(load_config()) if args.collect else insights.load()
    print(insights.summary(rows, limit=args.limit))
    return 0


def cmd_site(args: argparse.Namespace) -> int:
    from . import site as site_mod
    out = site_mod.build(load_config())
    print(f"✅ リンクページを更新: {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(prog="movie-reels", description="映画リールの生成と自動投稿")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("check", help="環境と各APIの疎通を確認").set_defaults(func=cmd_check)

    p = sub.add_parser("build", help="キューの先頭からリールを生成")
    p.add_argument("--mode", choices=["weekday", "wednesday", "saturday"], required=True)
    p.add_argument("--skip-if-posted-today", dest="skip_if_posted_today", action="store_true",
                   help="日本時間の今日すでに投稿済みなら何もしない")
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("preview", help="キューを使わず1本だけ試作")
    p.add_argument("--title", required=True)
    p.add_argument("--year", default="")
    p.add_argument("--director", default="")
    p.add_argument("--hook", default="")
    p.add_argument("--comment", default="")
    p.add_argument("--extra", default="")
    p.set_defaults(func=cmd_preview)

    p = sub.add_parser("publish", help="直前に生成したリールを投稿")
    p.add_argument("--video-url", dest="video_url", default=None)
    p.add_argument("--cover-url", dest="cover_url", default=None)
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_publish)

    sub.add_parser("site", help="プロフィール用のリンクページ(docs/index.html)を更新") \
        .set_defaults(func=cmd_site)

    sub.add_parser("youtube-auth", help="YouTube への投稿を承認する（初回だけ）") \
        .set_defaults(func=cmd_youtube_auth)
    sub.add_parser("youtube-upload", help="直前に生成したリールを YouTube ショートにも投稿") \
        .set_defaults(func=cmd_youtube_upload)

    p = sub.add_parser("stats", help="投稿ごとの閲覧データを表示（--collect で取り直して保存）")
    p.add_argument("--collect", action="store_true")
    p.add_argument("--limit", type=int, default=15)
    p.set_defaults(func=cmd_stats)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
