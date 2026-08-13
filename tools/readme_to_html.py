"""README.md をブラウザで読める README.html に変換する。

    pip install markdown
    python tools/readme_to_html.py

出力された README.html をダブルクリックすれば Edge などで開けます。
"""
from __future__ import annotations

import sys
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent

CSS = """
:root { color-scheme: light dark; }
* { box-sizing: border-box; }
body {
  margin: 0; padding: 48px 24px 120px;
  font-family: "Yu Gothic UI", "Yu Gothic", Meiryo, system-ui, sans-serif;
  line-height: 1.85; font-size: 16px;
  color: #1c1c1f; background: #fbfbfa;
}
main { max-width: 860px; margin: 0 auto; }
h1 { font-size: 2.1em; margin: 0 0 .6em; padding-bottom: .35em; border-bottom: 3px solid #ffc94a; }
h2 { font-size: 1.45em; margin: 2.4em 0 .7em; padding-bottom: .3em; border-bottom: 1px solid #e2e2dd; }
h3 { font-size: 1.15em; margin: 1.9em 0 .5em; }
p, li { overflow-wrap: anywhere; }
a { color: #b8860b; }
code {
  font-family: Consolas, "Courier New", monospace; font-size: .9em;
  background: #f0efea; padding: .15em .4em; border-radius: 4px;
}
pre {
  background: #24242a; color: #f2f2ef; padding: 16px 18px; border-radius: 8px;
  overflow-x: auto; line-height: 1.6;
}
pre code { background: none; padding: 0; color: inherit; }
table { border-collapse: collapse; width: 100%; margin: 1.2em 0; display: block; overflow-x: auto; }
th, td { border: 1px solid #dedede; padding: 9px 13px; text-align: left; vertical-align: top; }
th { background: #f4f3ee; white-space: nowrap; }
tr:nth-child(even) td { background: #faf9f6; }
blockquote {
  margin: 1.2em 0; padding: .1em 1.1em; border-left: 4px solid #ffc94a;
  background: #fffdf4; color: #4a4a44;
}
hr { border: none; border-top: 1px solid #e2e2dd; margin: 2.6em 0; }
@media (prefers-color-scheme: dark) {
  body { color: #e6e6e2; background: #17171a; }
  h2 { border-bottom-color: #33333a; }
  a { color: #ffc94a; }
  code { background: #2a2a30; }
  th { background: #23232a; }
  td, th { border-color: #35353d; }
  tr:nth-child(even) td { background: #1d1d22; }
  blockquote { background: #201f1a; color: #cfcfc7; }
  hr { border-top-color: #33333a; }
}
"""


def main() -> int:
    source = ROOT / "README.md"
    if not source.exists():
        print(f"README.md が見つかりません: {source}")
        return 1
    body = markdown.markdown(
        source.read_text(encoding="utf-8"),
        extensions=["tables", "fenced_code", "toc", "sane_lists"],
    )
    out = ROOT / "README.html"
    out.write_text(
        "<!doctype html>\n<html lang=\"ja\">\n<head>\n"
        "<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        "<title>映画リール 自動投稿 — 手順書</title>\n"
        f"<style>{CSS}</style>\n</head>\n<body>\n<main>\n{body}\n</main>\n</body>\n</html>\n",
        encoding="utf-8",
    )
    print(f"生成しました: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
