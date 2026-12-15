"""日本語まじりテキストの折り返しと描画ヘルパー。"""
from __future__ import annotations

from PIL import ImageFont

# 行頭に来てはいけない文字（禁則処理・簡易版）
_NO_LINE_START = set("、。，．・：；）」』】〉》〕｝］!?！？ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶー")
# 行末に来てはいけない文字
_NO_LINE_END = set("（「『【〈《〔｛［")
# 英単語の途中で切りたくないので、ASCII は語単位で扱う
_ASCII_WORD = set(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'’-"
)


def load_font(spec: tuple[str, int], size: int) -> ImageFont.FreeTypeFont:
    path, index = spec
    return ImageFont.truetype(path, size=size, index=index)


def sanitize(text: str) -> str:
    """日本語フォントに字形が無い文字（絵文字・記号）を落として豆腐□を防ぐ。

    キャプション側では絵文字をそのまま使うので、映像に焼き込むテキストだけに適用する。
    """
    keep = {0x2605, 0x2606, 0x266A, 0x2660, 0x2663, 0x2665, 0x2666}  # ★☆♪♠♣♥♦ は和文フォントにある
    out = []
    for ch in text:
        cp = ord(ch)
        if cp in keep or 0x2190 <= cp <= 0x21FF or 0x2460 <= cp <= 0x24FF:  # 矢印・①②③も残す
            out.append(ch)
        elif cp > 0xFFFF or 0x2300 <= cp <= 0x27BF or 0xFE00 <= cp <= 0xFE0F or 0x2B00 <= cp <= 0x2BFF:
            continue
        else:
            out.append(ch)
    return "".join(out).strip()


def _kind(ch: str) -> str:
    cp = ord(ch)
    if ch in _ASCII_WORD:
        return "ascii"
    if 0x3041 <= cp <= 0x309F:
        return "hira"
    if 0x30A0 <= cp <= 0x30FF or ch == "ー":
        return "kata"
    if 0x4E00 <= cp <= 0x9FFF or ch in "々〆ヶ":
        return "kanji"
    return "other"


_PARTICLE_END = set("てでがはをもにのへやかと")


def _can_break(prev: str, ch: str, run: str = "") -> bool:
    """prev と ch の間で改行してよいか（文節の切れ目の簡易判定）。run は直前までのひらがなの連なり。"""
    if ch in _NO_LINE_START or prev in _NO_LINE_END:
        return False                       # 禁則
    pk, ck = _kind(prev), _kind(ch)
    if prev in "」』）" and ck == "hira":
        return False                       # 「かっこいい」|が のように助詞だけが次の行に行くのを防ぐ
    if prev in "、。，．！？!?」』）・ 　" or ch in "「『（ 　":
        return True                        # 句読点・かっこ・空白の前後
    if pk == "hira" and ck in ("kanji", "kata", "ascii"):
        return True                        # 「意味が|大人に」のような助詞・活用語尾のあと
    if pk == "hira" and ck == "hira" and prev in _PARTICLE_END and len(run) >= 3:
        return True                        # 「なって|わかる」「だったの|かもしれない」
    return False


def _segments(paragraph: str) -> list[str]:
    """改行してよい位置で区切った文節もどきの列。"""
    out: list[str] = []
    buf = ""
    run = ""  # 直前のひらがなの連なり（漢字・カタカナを含めた語の長さの目安）
    for ch in paragraph:
        if buf and _can_break(buf[-1], ch, run):
            out.append(buf)
            buf = ""
            run = ""
        buf += ch
        run = run + ch if _kind(ch) in ("hira", "kanji", "kata") else ""
    if buf:
        out.append(buf)
    # 「に、」「も、」「いく」のような2文字以下のひらがなだけの文節は前の文節につなげる
    merged: list[str] = []
    for seg in out:
        core = seg.rstrip("".join(_NO_LINE_START) + " 　")
        if merged and 0 < len(core) <= 2 and all(_kind(c) == "hira" for c in core):
            merged[-1] += seg
        else:
            merged.append(seg)
    return merged


def _visible_width(font: ImageFont.FreeTypeFont, line: str) -> float:
    """行末の句読点・閉じかっこはぶら下げてよいので、幅の判定から外す。"""
    return font.getlength(line.rstrip("".join(_NO_LINE_START) + " 　"))


def _wrap(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> tuple[list[str], bool]:
    """(行のリスト, 文節の途中で強制的に切ったか)。"""
    lines: list[str] = []
    forced = False
    for paragraph in sanitize(text).split("\n"):
        if not paragraph:
            lines.append("")
            continue
        current = ""
        for seg in _segments(paragraph):
            candidate = current + seg
            if _visible_width(font, candidate) <= max_width:
                current = candidate
                continue
            if current:
                lines.append(current.rstrip())
                current = ""
            seg = seg.lstrip()
            if _visible_width(font, seg) <= max_width:
                current = seg
                continue
            # 1文節が1行に収まらない: 文字単位で切る（禁則だけは守る）
            forced = True
            for ch in seg:
                cand = current + ch
                if current and _visible_width(font, cand) > max_width and ch not in _NO_LINE_START:
                    if current[-1] in _NO_LINE_END:
                        lines.append(current[:-1])
                        current = current[-1] + ch
                    else:
                        lines.append(current)
                        current = ch
                else:
                    current = cand
        if current:
            lines.append(current.rstrip())
    return lines, forced


def wrap(text: str, font: ImageFont.FreeTypeFont, max_width: int,
         max_lines: int | None = None, ellipsis: str = "…") -> list[str]:
    """max_width(px) に収まるよう文節の切れ目で折り返す。max_lines を超える分は省略記号で打ち切る。"""
    lines, _ = _wrap(text, font, max_width)
    if max_lines is not None and len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and font.getlength(last + ellipsis) > max_width:
            last = last[:-1]
        lines[-1] = last + ellipsis
    return lines


def _breaks_inside_quote(lines: list[str]) -> bool:
    """かぎかっこの途中で改行しているか（「机の上に立／て」のような読みにくい折り返し）。"""
    depth = 0
    for line in lines[:-1]:
        depth += sum(line.count(c) for c in "「『") - sum(line.count(c) for c in "」』")
        if depth > 0:
            return True
    return False


def fit_font(text: str, spec: tuple[str, int], max_width: int, max_height: int,
             start_size: int, min_size: int = 24, line_gap: float = 1.28,
             max_lines: int = 4) -> tuple[ImageFont.FreeTypeFont, list[str]]:
    """指定の箱に収まる最大のフォントサイズを二分せず線形に探す（サイズ幅は小さいので十分速い）。"""
    size = start_size
    first_fit = None
    while size > min_size:
        font = load_font(spec, size)
        lines, forced = _wrap(text, font, max_width)
        if len(lines) <= max_lines and len(lines) * size * line_gap <= max_height:
            # 単語やかぎかっこの途中で切れる・2文字以下の行が途中に残るなら、
            # 少し小さくして収まるか試す（最初に収まった大きさから最大28px）
            orphan = any(len(l.strip()) <= 2 for l in lines[:-1])
            if not forced and not orphan and not _breaks_inside_quote(lines):
                return font, lines
            if first_fit is None:
                first_fit = (font, lines, size)
            elif size <= first_fit[2] - 28:
                return first_fit[0], first_fit[1]
        size -= 4
    if first_fit is not None:
        return first_fit[0], first_fit[1]
    font = load_font(spec, min_size)
    return font, wrap(text, font, max_width, max_lines=max_lines)
