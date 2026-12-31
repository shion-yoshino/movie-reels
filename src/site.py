"""紹介した映画のブログ（GitHub Pages）を生成する。

- docs/index.html        記事一覧（新しい順）＋ 以前紹介した作品のリンク
- docs/m/<id>.html       作品ごとの紹介記事（平日の1本紹介）
- docs/l/<id>.html       5選ごとのまとめ記事（土曜）
- docs/sitemap.xml, robots.txt  検索エンジン向け

投稿済み（posted_at が埋まっている）の作品だけを載せる。
投稿のたびに workflow から呼ばれ、全ページを作り直す。
"""
from __future__ import annotations

import csv
import datetime
import html
import json
from pathlib import Path

from . import affiliate, backdrop, posts
from .config import ROOT
from .movies import Movie, batch_page_id, from_row
from .queue import SATURDAY_CSV, WEDNESDAY_CSV, WEEKDAY_CSV

DOCS = ROOT / "docs"
JST = datetime.timezone(datetime.timedelta(hours=9))
e = html.escape


# --- データ ---------------------------------------------------------------

def _rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [r for r in csv.DictReader(f) if (r.get("posted_at") or "").strip()]


def _entries() -> list[dict]:
    rec = posts.load()
    entries: list[dict] = []
    for r in _rows(WEEKDAY_CSV):
        m = from_row(r)
        entries.append({"kind": "single", "posted_at": r["posted_at"], "movie": m,
                        "page_id": m.page_id, "url": f"m/{m.page_id}.html", "rec": rec.get(m.key, {})})

    batches: dict[str, dict] = {}
    list_rows = _rows(SATURDAY_CSV) + (_rows(WEDNESDAY_CSV) if WEDNESDAY_CSV.exists() else [])
    for r in list_rows:
        b = batches.setdefault(r["batch"], {"kind": "top5", "posted_at": r["posted_at"], "theme": "",
                                            "items": [], "batch": r["batch"]})
        if (r.get("theme") or "").strip():
            b["theme"] = r["theme"].strip()
        b["items"].append((int(r.get("rank") or 0), from_row(r)))
    for b in batches.values():
        b["items"] = [m for _, m in sorted(b["items"], key=lambda x: x[0])]
        b["theme"] = b["theme"] or "今週の5選"
        b["page_id"] = batch_page_id(b["batch"])
        b["url"] = f"l/{b['page_id']}.html"
        b["rec"] = rec.get(f"batch:{b['batch']}", {})
        entries.append(b)

    entries.sort(key=lambda x: x["posted_at"], reverse=True)
    return entries


def _hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def _date(iso: str) -> str:
    try:
        d = datetime.datetime.fromisoformat(iso).astimezone(JST)
        return f"{d.year}.{d.month}.{d.day}"
    except ValueError:
        return ""


def _iso(iso: str) -> str:
    try:
        return datetime.datetime.fromisoformat(iso).astimezone(JST).isoformat(timespec="seconds")
    except ValueError:
        return ""


def _palette_style(key: str) -> str:
    p = backdrop.palette_for(key)
    return f"--accent:{_hex(p.accent)};--c1:{_hex(p.blobs[0])};--c2:{_hex(p.bg)}"


# --- 部品 -----------------------------------------------------------------

def _buttons(movie: Movie, cfg: dict, compact: bool = False) -> str:
    out = []
    for link in affiliate.links_for(movie, cfg):
        label = (link.short or link.label) if compact else link.label
        out.append(f'<a class="btn {link.shop}" href="{e(link.url)}" target="_blank" '
                   f'rel="sponsored noopener">{e(label)}</a>')
    cls = "btns compact" if compact else "btns"
    return f'<div class="{cls}">{"".join(out)}</div>' if out else ""


def _video_links(rec: dict) -> str:
    out = []
    if rec.get("ig"):
        out.append(f'<a class="btn ig" href="{e(rec["ig"])}" target="_blank" rel="noopener">Instagram のリールを見る</a>')
    if rec.get("yt"):
        out.append(f'<a class="btn yt" href="https://www.youtube.com/shorts/{e(rec["yt"])}" '
                   f'target="_blank" rel="noopener">YouTube ショートで見る</a>')
    return f'<div class="btns">{"".join(out)}</div>' if out else ""


def _q(*parts: str) -> str:
    return e(" ".join(p for p in parts if p).lower(), quote=True)


def _paras(text: str) -> str:
    return "".join(f"<p>{e(t)}</p>" for t in text.split("\n") if t.strip())


# --- 一覧ページ -----------------------------------------------------------

def _card_single(x: dict, cfg: dict) -> str:
    m: Movie = x["movie"]
    meta = " / ".join(p for p in (m.year, m.director) if p)
    thumb = x["rec"].get("img")
    return f"""
<article class="card" style="{_palette_style(m.key)}" data-q="{_q(m.title, m.director, m.year, m.comment)}">
  <a class="cardlink" href="{x['url']}">
    {f'<img class="thumb" src="{e(thumb)}" alt="『{e(m.title)}』の紹介" loading="lazy">' if thumb else ''}
    <div class="head"><span class="tag">今日の1本</span><time>{_date(x['posted_at'])}</time></div>
    <h2>{e(m.title)}</h2>
    {f'<div class="meta">{e(meta)}</div>' if meta else ''}
    {f'<div class="hook">{e(m.hook)}</div>' if m.hook else ''}
    <div class="more">記事を読む →</div>
  </a>
  {_buttons(m, cfg, compact=True)}
</article>"""


def _card_top5(x: dict, cfg: dict) -> str:
    names = "".join(f"<li><span>{i}</span>{e(m.title)}</li>" for i, m in enumerate(x["items"], 1))
    thumb = x["rec"].get("img")
    return f"""
<article class="card top5" style="{_palette_style(x['theme'])}"
  data-q="{_q(x['theme'], *[m.title for m in x['items']])}">
  <a class="cardlink" href="{x['url']}">
    {f'<img class="thumb" src="{e(thumb)}" alt="{e(x["theme"])}" loading="lazy">' if thumb else ''}
    <div class="head"><span class="tag">おすすめ{len(x['items'])}選</span><time>{_date(x['posted_at'])}</time></div>
    <h2>{e(x['theme'])}</h2>
    <ol class="mini">{names}</ol>
    <div class="more">記事を読む →</div>
  </a>
</article>"""


def _archive(entries: list[dict], cfg: dict) -> str:
    shown = set()
    for x in entries:
        for m in ([x["movie"]] if x["kind"] == "single" else x["items"]):
            shown.add(affiliate.normalize(m.title))
    rows = []
    for p in affiliate.products():
        if affiliate.normalize(p["title"]) in shown:
            continue
        m = Movie(title=p["title"].strip())
        fmt = (p.get("format") or "").strip()
        rows.append(f"""
    <li data-q="{_q(m.title)}"><div class="item">
      <h3>{e(m.title)}</h3>{f'<div class="meta">{e(fmt)}</div>' if fmt else ''}
      {_buttons(m, cfg, compact=True)}</div></li>""")
    if not rows:
        return ""
    return f"""
<article class="card archive" style="--accent:#d9c08a;--c1:#2a2620;--c2:#141317" data-q="これまで">
  <div class="head"><span class="tag">これまでに紹介した作品</span></div>
  <ol>{''.join(rows)}</ol>
</article>"""


# --- 記事ページ -----------------------------------------------------------

def _related(entries: list[dict], current: str, n: int = 3) -> str:
    others = [x for x in entries if x["page_id"] != current][:n]
    if not others:
        return ""
    items = []
    for x in others:
        title = f"『{x['movie'].title}』" if x["kind"] == "single" else x["theme"]
        sub = x["movie"].hook if x["kind"] == "single" else "5選"
        items.append(f'<li><a href="../{x["url"]}"><strong>{e(title)}</strong><span>{e(sub)}</span></a></li>')
    return f'<section><h2>あわせて読みたい</h2><ul class="related">{"".join(items)}</ul></section>'


def _article_single(x: dict, entries: list[dict], cfg: dict) -> str:
    m: Movie = x["movie"]
    rec = x["rec"]
    rows = "".join(f"<tr><th>{k}</th><td>{e(v)}</td></tr>" for k, v in (("公開年", m.year), ("監督", m.director)) if v)
    body = f"""
  <div class="head"><span class="tag">今日の1本</span><time datetime="{_iso(x['posted_at'])}">{_date(x['posted_at'])}</time></div>
  <h1>『{e(m.title)}』</h1>
  {f'<div class="meta">{e(m.meta_line.replace("　/　", " / "))}</div>' if m.meta_line else ''}
  {f'<p class="lead">{e(m.hook)}</p>' if m.hook else ''}
  {f'<img class="hero" src="../{e(rec["img"])}" alt="『{e(m.title)}』の紹介画像">' if rec.get("img") else ''}
  {f'<section><h2>ここが好き</h2>{_paras(m.comment)}</section>' if m.comment else ''}
  {f'<section><h2>レビュー</h2>{_paras(m.review)}</section>' if m.review else ''}
  {f'<section><h2>こんな人におすすめ</h2><p>{e(m.extra)}</p></section>' if m.extra else ''}
  {f'<section><h2>作品情報</h2><table class="info">{rows}</table></section>' if rows else ''}
  <section><h2>配信・購入</h2>{_buttons(m, cfg) or '<p>リンクを準備中です。</p>'}</section>
  {f'<section><h2>動画で見る</h2>{_video_links(rec)}</section>' if _video_links(rec) else ''}
  {_related(entries, x['page_id'])}"""
    desc = (m.comment or m.hook or m.title)[:110]
    title = f"『{m.title}』" + (f"（{m.year}）" if m.year else "") + f"レビュー｜{m.hook or 'おすすめ映画'}"
    ld = {"@context": "https://schema.org", "@type": "Article", "headline": title[:110],
          "datePublished": _iso(x["posted_at"]), "inLanguage": "ja",
          "author": {"@type": "Person", "name": "shionmovie"},
          "about": {"@type": "Movie", "name": m.title,
                    **({"dateCreated": m.year} if m.year else {}),
                    **({"director": {"@type": "Person", "name": m.director}} if m.director else {})}}
    return _page(cfg, title, desc, f"m/{x['page_id']}.html", rec.get("img"), body, ld, depth=1,
                 style=_palette_style(m.key))


def _article_top5(x: dict, entries: list[dict], cfg: dict) -> str:
    singles = {affiliate.normalize(y["movie"].title): y for y in entries if y["kind"] == "single"}
    items = []
    for i, m in enumerate(x["items"], 1):
        meta = " / ".join(p for p in (m.year, m.director) if p)
        own = singles.get(affiliate.normalize(m.title))
        items.append(f"""
    <li><div class="rank">{i}</div><div class="item">
      <h3>『{e(m.title)}』</h3>
      {f'<div class="meta">{e(meta)}</div>' if meta else ''}
      {f'<p>{e(m.comment)}</p>' if m.comment else ''}
      {f'<p><a href="../{own["url"]}">この作品の紹介記事を読む →</a></p>' if own else ''}
      {_buttons(m, cfg, compact=True)}
    </div></li>""")
    rec = x["rec"]
    body = f"""
  <div class="head"><span class="tag">おすすめ{len(x['items'])}選</span><time datetime="{_iso(x['posted_at'])}">{_date(x['posted_at'])}</time></div>
  <h1>{e(x['theme'])}</h1>
  <p class="lead">{e(x['theme'])}として、{len(x['items'])}本を選びました。気になる1本から観てみてください。</p>
  {f'<img class="hero" src="../{e(rec["img"])}" alt="{e(x["theme"])}">' if rec.get("img") else ''}
  <section class="top5"><ol>{''.join(items)}</ol></section>
  {f'<section><h2>動画で見る</h2>{_video_links(rec)}</section>' if _video_links(rec) else ''}
  {_related(entries, x['page_id'])}"""
    names = "、".join(f"『{m.title}』" for m in x["items"])
    desc = f"{x['theme']}：{names}"[:120]
    ld = {"@context": "https://schema.org", "@type": "Article", "headline": f"{x['theme']}【5選】",
          "datePublished": _iso(x["posted_at"]), "inLanguage": "ja",
          "author": {"@type": "Person", "name": "shionmovie"}}
    return _page(cfg, f"{x['theme']}【5選】", desc, f"l/{x['page_id']}.html", rec.get("img"), body, ld,
                 depth=1, style=_palette_style(x["theme"]))


# --- 共通レイアウト -------------------------------------------------------

CSS = """
:root{--bg:#0d0d10;--fg:#f2f2f4;--sub:#a9a9b3;--line:#26262d}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--fg);
  font-family:"Hiragino Sans","Noto Sans JP","Yu Gothic UI",Meiryo,system-ui,sans-serif;line-height:1.8}
a{color:inherit}
.wrap{max-width:680px;margin:0 auto;padding:24px 16px 64px}
header.site{text-align:center;padding:10px 0 6px}
header.site h1,header.site .logo{font-size:28px;letter-spacing:.04em;margin:0;font-weight:800;text-decoration:none}
header.site p{color:var(--sub);margin:4px 0 14px;font-size:14px}
.ig-link{display:inline-block;padding:8px 16px;border-radius:999px;border:1px solid #3a3a44;text-decoration:none;font-size:13px;font-weight:700;margin:0 4px}
.pr{margin:18px 0 14px;padding:10px 14px;border-radius:10px;background:#1a1a20;color:var(--sub);font-size:12.5px}
.search{width:100%;margin:0 0 18px;padding:12px 14px;border-radius:12px;border:1px solid var(--line);background:#15151a;color:var(--fg);font-size:16px}
.card{position:relative;margin:0 0 16px;padding:18px;border-radius:18px;overflow:hidden;
  background:radial-gradient(120% 90% at 85% 0%,var(--c1),transparent 60%),var(--c2);border:1px solid rgba(255,255,255,.06)}
.cardlink{display:block;text-decoration:none}
.thumb{float:right;width:96px;aspect-ratio:3/4;object-fit:cover;border-radius:10px;margin:0 0 8px 12px}
.head{display:flex;gap:10px;align-items:center;margin-bottom:6px}
.tag{background:var(--accent,#ffc94a);color:#111;font-weight:800;font-size:12px;padding:3px 10px;border-radius:999px}
time{color:var(--sub);font-size:12px}
h1{font-size:30px;line-height:1.3;margin:8px 0 4px}
h2{font-size:22px;line-height:1.35;margin:6px 0 4px}
.card h2{font-size:24px}
h3{font-size:18px;line-height:1.4;margin:0 0 2px}
.meta{color:var(--sub);font-size:13px}
.hook,.lead{color:var(--accent,#ffc94a);font-weight:700;margin:10px 0 0}
.lead{font-size:18px}
.more{margin-top:10px;font-size:13px;font-weight:700;color:var(--accent,#ffc94a);clear:both}
.mini{list-style:none;padding:0;margin:8px 0 0;font-size:14px}
.mini li span{display:inline-block;width:1.4em;color:var(--accent);font-weight:800}
.btns{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
.btn{flex:1 1 auto;text-align:center;padding:11px 14px;border-radius:12px;font-weight:800;font-size:14px;text-decoration:none;color:#111;min-width:140px}
.btn.amazon{background:#ffb84d}.btn.rakuten{background:#ff5a5a;color:#fff}
.btn.ig{background:linear-gradient(45deg,#f9a03f,#d6249f,#285aeb);color:#fff}.btn.yt{background:#ff0033;color:#fff}
.btns.compact{gap:6px;margin-top:10px}
.btns.compact .btn{min-width:0;flex:1 1 0;padding:8px 6px;font-size:12.5px;border-radius:10px;white-space:nowrap}
.top5 ol,.archive ol{list-style:none;padding:0;margin:10px 0 0}
.top5 li,.archive li{display:flex;gap:12px;padding:14px 0;border-top:1px solid rgba(255,255,255,.08)}
.rank{font-size:30px;font-weight:900;color:var(--accent);min-width:28px;line-height:1.1}
.item{flex:1;min-width:0}.item p{margin:6px 0 0;font-size:15px}
article.post{padding:20px 18px;border-radius:18px;background:radial-gradient(120% 60% at 85% 0%,var(--c1),transparent 60%),var(--c2)}
article.post section{margin-top:26px}
article.post p{margin:8px 0;font-size:16px}
.hero{display:block;width:100%;max-width:420px;margin:18px auto 0;aspect-ratio:3/4;object-fit:cover;border-radius:14px}
.info{border-collapse:collapse;width:100%;font-size:15px}
.info th{text-align:left;color:var(--sub);font-weight:600;width:6em;padding:6px 0;border-bottom:1px solid var(--line)}
.info td{padding:6px 0;border-bottom:1px solid var(--line)}
.related{list-style:none;padding:0;margin:0}
.related a{display:block;padding:12px 0;border-top:1px solid var(--line);text-decoration:none}
.related strong{display:block}.related span{color:var(--sub);font-size:13px}
.back{display:inline-block;margin-bottom:14px;color:var(--sub);font-size:14px;text-decoration:none}
footer{margin-top:28px;color:var(--sub);font-size:12px;text-align:center;line-height:1.8}
footer a{color:var(--sub)}
"""

JS = """
const box=document.getElementById('q');
box&&box.addEventListener('input',()=>{const v=box.value.trim().toLowerCase();
document.querySelectorAll('.card:not(.archive)').forEach(c=>{c.style.display=!v||c.dataset.q.includes(v)?'':'none'});
document.querySelectorAll('.archive li').forEach(li=>{li.style.display=!v||li.dataset.q.includes(v)?'':'none'})});
"""


def _disclosures(cfg: dict) -> list[str]:
    a = cfg.get("affiliate") or {}
    handle = (cfg.get("brand", {}).get("handle") or "").lstrip("@")
    out = ["当サイトはアフィリエイト広告（Amazonアソシエイト・楽天アフィリエイト）を利用しています。"]
    if (a.get("amazon_tag") or "").strip():
        out.append(f"Amazonのアソシエイトとして、{e(handle or '当サイト')}は適格販売により収入を得ています。")
    return out


def _page(cfg: dict, title: str, desc: str, path: str, img: str | None, body: str,
          ld: dict | None, depth: int, style: str = "") -> str:
    base = (cfg.get("affiliate") or {}).get("site_url", "").rstrip("/") + "/"
    handle = (cfg.get("brand", {}).get("handle") or "").lstrip("@")
    up = "../" * depth
    img_abs = base + img if img else ""
    disc = _disclosures(cfg)
    return f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)} | {e(handle)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(base + path)}">
<meta property="og:type" content="article">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(base + path)}">
<meta property="og:site_name" content="{e(handle)} | 紹介した映画">
{f'<meta property="og:image" content="{e(img_abs)}">' if img_abs else ''}
<meta name="twitter:card" content="summary_large_image">
<style>{CSS}</style>
{f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>' if ld else ''}
</head>
<body>
<div class="wrap">
  <a class="back" href="{up}">← 紹介した映画の一覧へ</a>
  <div class="pr">PR｜本記事にはアフィリエイト広告が含まれます。</div>
  <article class="post" style="{style}">{body}
  </article>
  <footer>{'<br>'.join(disc)}<br>
    リンク先の価格・配信状況は変わることがあります。最新の情報は各ショップでご確認ください。<br>
    <a href="https://www.instagram.com/{e(handle)}/" target="_blank" rel="noopener">Instagram @{e(handle)}</a> ・
    <a href="{up}privacy.html">プライバシーポリシー</a>
  </footer>
</div>
</body>
</html>
"""


def _index(entries: list[dict], cfg: dict) -> str:
    base = (cfg.get("affiliate") or {}).get("site_url", "").rstrip("/") + "/"
    handle = (cfg.get("brand", {}).get("handle") or "").lstrip("@")
    cards = "".join(_card_single(x, cfg) if x["kind"] == "single" else _card_top5(x, cfg) for x in entries)
    cards += _archive(entries, cfg)
    disc = _disclosures(cfg)
    updated = datetime.datetime.now(JST).strftime("%Y.%m.%d")
    desc = f"Instagram・YouTube の @{handle} で紹介した、80〜10年代を中心とした洋画の紹介記事と配信・購入リンク集"
    return f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(handle)} | 見終わった後、誰かに話したくなる洋画の紹介</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(base)}">
<meta property="og:type" content="website">
<meta property="og:title" content="{e(handle)} | 紹介した映画">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(base)}">
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
  <header class="site">
    <h1>{e(handle)}</h1>
    <p>見終わった後、誰かに話したくなる洋画を紹介しています</p>
    <a class="ig-link" href="https://www.instagram.com/{e(handle)}/" target="_blank" rel="noopener">Instagram</a>
    <a class="ig-link" href="https://www.youtube.com/@shionmovie_jp" target="_blank" rel="noopener">YouTube</a>
  </header>
  <div class="pr">PR｜{''.join(disc)}</div>
  <input id="q" class="search" type="search" placeholder="作品名・監督で探す" aria-label="作品を検索">
  {cards or '<p>まだ投稿がありません</p>'}
  <footer>{'<br>'.join(disc)}<br>
    リンク先の価格・配信状況は変わることがあります。最新の情報は各ショップでご確認ください。<br>
    <a href="privacy.html">プライバシーポリシー</a> ・ 最終更新 {updated}
  </footer>
</div>
<script>{JS}</script>
</body>
</html>
"""


def build(cfg: dict) -> Path:
    entries = _entries()
    DOCS.mkdir(exist_ok=True)
    (DOCS / "m").mkdir(exist_ok=True)
    (DOCS / "l").mkdir(exist_ok=True)

    (DOCS / "index.html").write_text(_index(entries, cfg), encoding="utf-8")
    urls = [""]
    for x in entries:
        page = _article_single(x, entries, cfg) if x["kind"] == "single" else _article_top5(x, entries, cfg)
        (DOCS / x["url"]).write_text(page, encoding="utf-8")
        urls.append(x["url"])

    base = (cfg.get("affiliate") or {}).get("site_url", "").rstrip("/") + "/"
    today = datetime.datetime.now(JST).date().isoformat()
    sm = "".join(f"<url><loc>{e(base + u)}</loc><lastmod>{today}</lastmod></url>" for u in urls)
    (DOCS / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{sm}</urlset>\n',
        encoding="utf-8")
    (DOCS / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}sitemap.xml\n", encoding="utf-8")
    (DOCS / ".nojekyll").write_text("", encoding="utf-8")
    return DOCS / "index.html"
