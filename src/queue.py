"""投稿キュー（CSV）の読み書き。Excel で開けるよう utf-8-sig で扱う。"""
from __future__ import annotations

import csv
import datetime
from pathlib import Path

from .config import ROOT

WEEKDAY_CSV = ROOT / "data" / "queue.csv"
SATURDAY_CSV = ROOT / "data" / "saturday.csv"
WEDNESDAY_CSV = ROOT / "data" / "wednesday.csv"   # 水曜の3選（2027-01〜）

WEEKDAY_FIELDS = ["title", "year", "director", "hook", "comment", "extra", "review",
                  "motif", "posted_at", "post_id"]
SATURDAY_FIELDS = ["batch", "theme", "rank", "title", "year", "director", "comment",
                   "motif", "posted_at", "post_id"]


def _read(path: Path, fields: list[str]) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"キューがありません: {path}")
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        for key in fields:
            row.setdefault(key, "")
            if row[key] is None:
                row[key] = ""
    return rows


def _write(path: Path, fields: list[str], rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _unposted(row: dict) -> bool:
    return not (row.get("posted_at") or "").strip()


JST = datetime.timezone(datetime.timedelta(hours=9))


POSTING_DAYS = {"weekday": {0, 2, 4}, "wednesday": {2}, "saturday": {5}}  # 月水金 / 土（日本時間）


def is_posting_day(mode: str) -> bool:
    """日本時間の今日が、そのモードの投稿日か。

    GitHub の定期実行は半日以上遅れることがあり、水曜の分が木曜の朝に動くと
    「木曜はまだ投稿していない」と判断して次の作品を出してしまう。投稿日以外は動かさない。
    """
    return datetime.datetime.now(JST).weekday() in POSTING_DAYS[mode]


def posted_today(mode: str) -> bool:
    """日本時間の今日、そのモードの投稿がもう済んでいるか（予備の定期実行で二重投稿しないため）。"""
    # 水曜は平日の枠で3選を出すので、平日モードは queue.csv と wednesday.csv の両方を見る
    paths = [(WEEKDAY_CSV, WEEKDAY_FIELDS), (WEDNESDAY_CSV, SATURDAY_FIELDS)] if mode in ("weekday", "wednesday") \
        else [(SATURDAY_CSV, SATURDAY_FIELDS)]
    today = datetime.datetime.now(JST).date()
    rows = [r for path, fields in paths if path.exists() for r in _read(path, fields)]
    for row in rows:
        stamp = (row.get("posted_at") or "").strip()
        if not stamp:
            continue
        try:
            if datetime.datetime.fromisoformat(stamp).astimezone(JST).date() == today:
                return True
        except ValueError:
            continue
    return False


# --- 平日 ----------------------------------------------------------------

def next_weekday() -> tuple[int, dict]:
    rows = _read(WEEKDAY_CSV, WEEKDAY_FIELDS)
    for i, row in enumerate(rows):
        if _unposted(row) and (row.get("title") or "").strip():
            return i, row
    raise SystemExit(
        "平日キュー（data/queue.csv）に未投稿の行がありません。作品を追加してください。"
    )


def mark_weekday(index: int, post_id: str) -> None:
    rows = _read(WEEKDAY_CSV, WEEKDAY_FIELDS)
    rows[index]["posted_at"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    rows[index]["post_id"] = post_id
    _write(WEEKDAY_CSV, WEEKDAY_FIELDS, rows)


def weekday_remaining() -> int:
    return sum(1 for r in _read(WEEKDAY_CSV, WEEKDAY_FIELDS) if _unposted(r))


# --- 土曜 ----------------------------------------------------------------

def next_saturday(path: Path = SATURDAY_CSV, default_theme: str = "今週の5選") -> tuple[str, str, list[dict]]:
    """未投稿の最初の batch を (batch, theme, rows) で返す。rows は rank 昇順。"""
    rows = _read(path, SATURDAY_FIELDS)
    order: list[str] = []
    groups: dict[str, list[dict]] = {}
    for row in rows:
        batch = (row.get("batch") or "").strip()
        if not batch:
            continue
        if batch not in groups:
            groups[batch] = []
            order.append(batch)
        groups[batch].append(row)

    for batch in order:
        group = groups[batch]
        if all(_unposted(r) for r in group):
            group.sort(key=lambda r: int(r.get("rank") or 0))
            theme = next((r.get("theme") or "").strip() for r in group if (r.get("theme") or "").strip())
            return batch, theme or default_theme, group
    raise SystemExit(
        f"リストのキュー（{path.name}）に未投稿の batch がありません。次の分を追加してください。"
    )


def mark_saturday(batch: str, post_id: str, path: Path = SATURDAY_CSV) -> None:
    rows = _read(path, SATURDAY_FIELDS)
    stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    for row in rows:
        if (row.get("batch") or "").strip() == batch:
            row["posted_at"] = stamp
            row["post_id"] = post_id
    _write(path, SATURDAY_FIELDS, rows)


def saturday_remaining(path: Path = SATURDAY_CSV) -> int:
    if not path.exists():
        return 0
    rows = _read(path, SATURDAY_FIELDS)
    batches = {(r.get("batch") or "").strip() for r in rows if _unposted(r) and (r.get("batch") or "").strip()}
    return len(batches)


def is_wednesday() -> bool:
    return datetime.datetime.now(JST).weekday() == 2
