"""プロフィールのリンク先ページ（GitHub Pages）を生成する。

投稿済み（posted_at が埋まっている）の作品だけを新しい順に並べ、
作品ごとに Amazon / 楽天のアフィリエイトリンクを付ける。
投稿のたびに workflow から呼ばれ、docs/index.html を上書きする。
"""
from __future__ import annotations

import csv
import datetime
import html
from pathlib import Path

from . import affiliate, backdrop
from .config import ROOT
from .movies import Movie, from_row
from .queue import SATURDAY_CSV, WEEKDAY_CSV

DOCS = ROOT / "docs"


def _rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [r for r in csv.DictReader(f) if (r.get("posted_at") or "").strip()]


def _entries() -> list[dict]:
    entries: list[dict] = []
    for r in _rows(WEEKDAY_CSV):
        entries.append({"kind": "single", "posted_at": r["posted_at"], "movie": from_row(r)})

    batches: dict[str, dict] = {}
    for r in _rows(SATURDAY_CSV):
        b = batches.setdefault(r["batch"], {"kind": "top5", "posted_at": r["posted_at"],
                                            "theme": "", "items": []})
        if (r.get("theme") or "").strip():
            b["theme"] = r["theme"].strip()
        b["items"].append((int(r.get("rank") or 0), from_row(r)))
    for b in batches.values():
        b["items"] = [m for _, m in sorted(b["items"], key=lambda x: x[0])]
        b["theme"] = b["theme"] or "今週の5選"
        entries.append(b)

    entries.sort(key=lambda e: e["posted_at"], reverse=True)
    return entries


def _hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def _date(iso: str) -> str:
    try:
        d = datetime.datetime.fromisoformat(iso).astimezone(datetime.timezone(datetime.timedelta(hours=9)))
        return f"{d.year}.{d.month}.{d.day}"
    except ValueError:
        return ""


def _buttons(movie: Movie, cfg: dict, compact: bool = False) -> str:
    out = []
    for link in affiliate.links_for(movie, cfg):
        label = (link.short or link.label) if compact else link.label
        out.append(f'<a class="btn {link.shop}" href="{html.escape(link.url)}" '
                   f'target="_blank" rel="sponsored noopener">{html.escape(label)}</a>')
    cls = "btns compact" if compact else "btns"
    return f'<div class="{cls}">{"".join(out)}</div>' if out else ""


def _search_text(*parts: str) -> str:
    return html.escape(" ".join(p for p in parts if p).lower(), quote=True)


def _single(e: dict, cfg: dict) -> str:
    m: Movie = e["movie"]
    pal = backdrop.palette_for(m.key)
    meta = " / ".join(p for p in (m.year, m.director) if p)
    body = "".join(f"<p>{html.escape(t)}</p>" for t in (m.comment, m.extra) if t)
    return f"""
<article class="card" style="--accent:{_hex(pal.accent)};--c1:{_hex(pal.blobs[0])};--c2:{_hex(pal.bg)}"
  data-q="{_search_text(m.title, m.director, m.year, m.comment)}">
  <div class="head">
    <span class="tag">今日の1本</span><time>{_date(e['posted_at'])}</time>
  </div>
  <h2>{html.escape(m.title)}</h2>
  {f'<div class="meta">{html.escape(meta)}</div>' if meta else ''}
  {f'<div class="hook">{html.escape(m.hook)}</div>' if m.hook else ''}
  <div class="body">{body}</div>
  {_buttons(m, cfg)}
</article>"""


def _top5(e: dict, cfg: dict) -> str:
    pal = backdrop.palette_for(e["theme"])
    rows = []
    for i, m in enumerate(e["items"], start=1):
        meta = " / ".join(p for p in (m.year, m.director) if p)
        rows.append(f"""
    <li>
      <div class="rank">{i}</div>
      <div class="item">
        <h3>{html.escape(m.title)}</h3>
        {f'<div class="meta">{html.escape(meta)}</div>' if meta else ''}
        {f'<p>{html.escape(m.comment)}</p>' if m.comment else ''}
        {_buttons(m, cfg, compact=True)}
      </div>
    </li>""")
    q = _search_text(e["theme"], *[m.title for m in e["items"]], *[m.director for m in e["items"]])
    return f"""
<article class="card top5" style="--accent:{_hex(pal.accent)};--c1:{_hex(pal.blobs[0])};--c2:{_hex(pal.bg)}"
  data-q="{q}">
  <div class="head">
    <span class="tag">今週の5選</span><time>{_date(e['posted_at'])}</time>
  </div>
  <h2>{html.escape(e['theme'])}</h2>
  <ol>{''.join(rows)}</ol>
</article>"""


def _archive(entries: list[dict], cfg: dict) -> str:
    """自動投稿より前に紹介した作品（product_links.csv）のうち、まだ載っていないもの。"""
    shown = set()
    for e in entries:
        for m in ([e["movie"]] if e["kind"] == "single" else e["items"]):
            shown.add(affiliate.normalize(m.title))
    rows = []
    for p in affiliate.products():
        if affiliate.normalize(p["title"]) in shown:
            continue
        m = Movie(title=p["title"].strip())
        fmt = (p.get("format") or "").strip()
        rows.append(f"""
    <li data-q="{_search_text(m.title)}">
      <div class="item">
        <h3>{html.escape(m.title)}</h3>
        {f'<div class="meta">{html.escape(fmt)}</div>' if fmt else ''}
        {_buttons(m, cfg, compact=True)}
      </div>
    </li>""")
    if not rows:
        return ""
    return f"""
<article class="card archive" style="--accent:#d9c08a;--c1:#2a2620;--c2:#141317" data-q="これまで">
  <div class="head"><span class="tag">これまでに紹介した作品</span></div>
  <ol>{''.join(rows)}</ol>
</article>"""


CSS = """
:root{--bg:#0d0d10;--fg:#f2f2f4;--sub:#a9a9b3;--line:#26262d}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--fg);
  font-family:"Hiragino Sans","Noto Sans JP","Yu Gothic UI",Meiryo,system-ui,sans-serif;line-height:1.7}
.wrap{max-width:640px;margin:0 auto;padding:28px 16px 64px}
header{text-align:center;padding:12px 0 8px}
header h1{font-size:30px;letter-spacing:.04em;margin:0}
header p{color:var(--sub);margin:6px 0 16px;font-size:14px}
.ig{display:inline-block;padding:9px 18px;border-radius:999px;border:1px solid #3a3a44;
  color:var(--fg);text-decoration:none;font-size:14px;font-weight:700}
.pr{margin:20px 0 14px;padding:10px 14px;border-radius:10px;background:#1a1a20;color:var(--sub);font-size:12.5px}
.search{width:100%;margin:0 0 18px;padding:12px 14px;border-radius:12px;border:1px solid var(--line);
  background:#15151a;color:var(--fg);font-size:16px}
.card{position:relative;margin:0 0 16px;padding:20px 18px 18px;border-radius:18px;overflow:hidden;
  background:radial-gradient(120% 90% at 85% 0%,var(--c1),transparent 60%),var(--c2);
  border:1px solid rgba(255,255,255,.06)}
.head{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px}
.tag{background:var(--accent);color:#111;font-weight:800;font-size:12px;padding:3px 10px;border-radius:999px}
time{color:var(--sub);font-size:12px}
h2{font-size:26px;line-height:1.3;margin:6px 0 4px;letter-spacing:.02em}
h3{font-size:19px;line-height:1.35;margin:0 0 2px}
.meta{color:var(--sub);font-size:13px}
.hook{color:var(--accent);font-weight:700;margin-top:10px}
.body p,.item p{margin:8px 0 0;font-size:15px}
.btns{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px}
.btn{flex:1 1 auto;text-align:center;padding:11px 14px;border-radius:12px;font-weight:800;font-size:14px;
  text-decoration:none;color:#111;min-width:140px}
.btn.amazon{background:#ffb84d}
.btn.rakuten{background:#ff5a5a;color:#fff}
.btns.compact{gap:6px;margin-top:10px}
.btns.compact .btn{min-width:0;flex:1 1 0;padding:8px 6px;font-size:12.5px;border-radius:10px;white-space:nowrap}
.top5 ol,.archive ol{list-style:none;padding:0;margin:10px 0 0}
.top5 li,.archive li{display:flex;gap:12px;padding:14px 0;border-top:1px solid rgba(255,255,255,.08)}
.archive h3{font-size:17px}
.rank{font-size:30px;font-weight:900;color:var(--accent);min-width:28px;line-height:1.1}
.item{flex:1;min-width:0}
.empty{color:var(--sub);text-align:center;padding:40px 0}
footer{margin-top:28px;color:var(--sub);font-size:12px;text-align:center;line-height:1.8}
"""

JS = """
const box=document.getElementById('q');
box&&box.addEventListener('input',()=>{const v=box.value.trim().toLowerCase();
document.querySelectorAll('.card:not(.archive)').forEach(c=>{c.style.display=!v||c.dataset.q.includes(v)?'':'none'});
document.querySelectorAll('.archive li').forEach(li=>{li.style.display=!v||li.dataset.q.includes(v)?'':'none'})});
"""


def build(cfg: dict) -> Path:
    entries = _entries()
    a = cfg.get("affiliate") or {}
    handle = (cfg.get("brand", {}).get("handle") or "").lstrip("@")
    cards = "".join(_single(e, cfg) if e["kind"] == "single" else _top5(e, cfg) for e in entries)
    cards += _archive(entries, cfg)
    if not cards:
        cards = '<div class="empty">まだ投稿がありません</div>'

    disclosures = ['当ページはアフィリエイト広告を利用しています。']
    if (a.get("amazon_tag") or "").strip():
        disclosures.append(f"Amazonのアソシエイトとして、{html.escape(handle or '当サイト')}は適格販売により収入を得ています。")
    if (a.get("rakuten_id") or "").strip():
        disclosures.append("楽天アフィリエイトを利用しています。")
    updated = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime("%Y.%m.%d")

    page = f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(handle)} | 紹介した映画のリンク集</title>
<meta name="description" content="Instagram @{html.escape(handle)} で紹介した映画の配信・購入リンク集">
<meta name="robots" content="index,follow">
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>{html.escape(handle)}</h1>
    <p>Instagramで紹介した映画の、配信・購入リンクをまとめています</p>
    <a class="ig" href="https://www.instagram.com/{html.escape(handle)}/" target="_blank" rel="noopener">Instagram を見る</a>
  </header>
  <div class="pr">PR｜{''.join(disclosures)}</div>
  <input id="q" class="search" type="search" placeholder="作品名・監督で探す" aria-label="作品を検索">
  {cards}
  <footer>
    {'<br>'.join(disclosures)}<br>
    リンク先の価格・配信状況は変わることがあります。最新の情報は各ショップでご確認ください。<br>
    最終更新 {updated}
  </footer>
</div>
<script>{JS}</script>
</body>
</html>
"""
    DOCS.mkdir(exist_ok=True)
    out = DOCS / "index.html"
    out.write_text(page, encoding="utf-8")
    (DOCS / ".nojekyll").write_text("", encoding="utf-8")
    return out
