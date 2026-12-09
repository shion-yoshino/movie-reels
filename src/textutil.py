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


def _tokens(text: str) -> list[str]:
    """ASCII 語はひとかたまり、それ以外は 1 文字ずつのトークン列にする。"""
    out: list[str] = []
    buf = ""
    for ch in text:
        if ch in _ASCII_WORD:
            buf += ch
        else:
            if buf:
                out.append(buf)
                buf = ""
            out.append(ch)
    if buf:
        out.append(buf)
    return out


_SOFT_BREAK = set("・、。，．！？!? 　")


def _soft_cut(line: str) -> int | None:
    """行内で改行してよい最後の位置（区切り文字の直後）。行末がすでに区切りなら None。"""
    if not line or line[-1] in _SOFT_BREAK:
        return None
    for i in range(len(line) - 1, 0, -1):
        if line[i - 1] in _SOFT_BREAK:
            return i
    return None


def wrap(text: str, font: ImageFont.FreeTypeFont, max_width: int,
         max_lines: int | None = None, ellipsis: str = "…") -> list[str]:
    """max_width(px) に収まるよう折り返す。max_lines を超える分は省略記号で打ち切る。"""
    lines: list[str] = []
    for paragraph in sanitize(text).split("\n"):
        if not paragraph:
            lines.append("")
            continue
        current = ""
        for token in _tokens(paragraph):
            candidate = current + token
            if current and font.getlength(candidate) > max_width:
                # 禁則: 次行頭が禁止文字ならぶら下げる
                if token in _NO_LINE_START:
                    current = candidate
                    continue
                # 禁則: 行末が禁止文字なら 1 文字送る
                if current and current[-1] in _NO_LINE_END:
                    lines.append(current[:-1])
                    current = current[-1] + token
                    continue
                # 語の途中で切れないよう、行内の最後の区切り（・、。空白など）で改行する
                # （「キャッチ・ミー・イ／フ・ユー」→「キャッチ・ミー・／イフ・ユー」）
                cut = _soft_cut(current)
                if cut and font.getlength(current[:cut]) >= max_width * 0.45:
                    lines.append(current[:cut].rstrip())
                    current = current[cut:].lstrip() + token
                    continue
                lines.append(current)
                current = token
            else:
                current = candidate
        if current:
            lines.append(current)

    if max_lines is not None and len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and font.getlength(last + ellipsis) > max_width:
            last = last[:-1]
        lines[-1] = last + ellipsis
    return lines


def fit_font(text: str, spec: tuple[str, int], max_width: int, max_height: int,
             start_size: int, min_size: int = 24, line_gap: float = 1.28,
             max_lines: int = 4) -> tuple[ImageFont.FreeTypeFont, list[str]]:
    """指定の箱に収まる最大のフォントサイズを二分せず線形に探す（サイズ幅は小さいので十分速い）。"""
    size = start_size
    while size > min_size:
        font = load_font(spec, size)
        lines = wrap(text, font, max_width)
        if len(lines) <= max_lines and len(lines) * size * line_gap <= max_height:
            return font, lines
        size -= 4
    font = load_font(spec, min_size)
    return font, wrap(text, font, max_width, max_lines=max_lines)
