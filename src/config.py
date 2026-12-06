"""設定ファイルと環境変数の読み込み、フォント解決。"""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_config() -> dict:
    with open(ROOT / "config.json", encoding="utf-8") as f:
        return json.load(f)


def load_dotenv() -> None:
    """.env があれば os.environ に流し込む（既存の環境変数は上書きしない）。"""
    path = ROOT / ".env"
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value
    _load_rotating_token()


TOKEN_FILE = ROOT / "data" / "ig_token.enc"


def _load_rotating_token() -> None:
    """data/ig_token.enc（毎週自動延長される暗号化トークン）があれば、それを優先して使う。

    GitHub Actions の refresh-token workflow がトークンを延長するたびにこのファイルを
    書き換える。復号できなければ IG_ACCESS_TOKEN（Secrets / .env）をそのまま使う。
    """
    if not (TOKEN_FILE.exists() and os.environ.get("TOKEN_KEY")):
        return
    import subprocess
    try:
        out = subprocess.run(
            ["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-a", "-A",
             "-pass", "env:TOKEN_KEY", "-in", str(TOKEN_FILE)],
            capture_output=True, text=True, check=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return
    token = out.stdout.strip()
    if token:
        os.environ["IG_ACCESS_TOKEN"] = token


def require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(
            f"環境変数 {name} が未設定です。.env.example をコピーして .env を作るか、"
            f"GitHub Secrets に登録してください。"
        )
    return value


# --- フォント ------------------------------------------------------------

_BOLD_CANDIDATES = [
    # Windows
    (r"C:\Windows\Fonts\YuGothB.ttc", 0),
    (r"C:\Windows\Fonts\meiryob.ttc", 0),
    (r"C:\Windows\Fonts\msgothic.ttc", 2),
    # Linux (GitHub Actions: apt install fonts-noto-cjk)
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 0),
    ("/usr/share/fonts/opentype/noto/NotoSansJP-Bold.otf", 0),
    ("/usr/share/fonts/truetype/fonts-japanese-gothic.ttf", 0),
    # macOS
    ("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc", 0),
]

_REGULAR_CANDIDATES = [
    (r"C:\Windows\Fonts\YuGothR.ttc", 0),
    (r"C:\Windows\Fonts\meiryo.ttc", 0),
    (r"C:\Windows\Fonts\msgothic.ttc", 0),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
    ("/usr/share/fonts/opentype/noto/NotoSansJP-Regular.otf", 0),
    ("/usr/share/fonts/truetype/fonts-japanese-gothic.ttf", 0),
    ("/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc", 0),
]


def _resolve(configured_path, configured_index, candidates) -> tuple[str, int]:
    if configured_path:
        p = Path(configured_path)
        if not p.is_absolute():
            p = ROOT / p
        if p.exists():
            return str(p), int(configured_index or 0)
        raise SystemExit(f"config.json で指定されたフォントが見つかりません: {p}")

    # assets/fonts に置かれたものを最優先で拾う
    local = ROOT / "assets" / "fonts"
    if local.is_dir():
        for f in sorted(local.iterdir()):
            if f.suffix.lower() in {".ttf", ".otf", ".ttc"}:
                return str(f), 0

    for path, index in candidates:
        if Path(path).exists():
            return path, index

    raise SystemExit(
        "日本語フォントが見つかりません。assets/fonts/ に .ttf/.otf を置くか、"
        "config.json の font.bold_path を設定してください。"
    )


def resolve_fonts(cfg: dict) -> dict:
    fc = cfg.get("font", {})
    bold = _resolve(fc.get("bold_path"), fc.get("bold_index"), _BOLD_CANDIDATES)
    regular = _resolve(fc.get("regular_path"), fc.get("regular_index"), _REGULAR_CANDIDATES)
    return {"bold": bold, "regular": regular}
