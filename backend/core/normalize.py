"""Port of src/lib/normalize.ts. Invisible characters are written as explicit
escapes so they can never be corrupted by copy/paste."""
import re

_YEH = re.compile("[يى]")
_KAF = re.compile("ك")
_DIACRITICS = re.compile("[ً-ٰٟ]")  # [ً-ٰٟ]
_INVISIBLE = re.compile("[‌‍‎‏]")  # ZWNJ ZWJ LRM RLM
_PUNCT = re.compile("[|،,؛;:()\\[\\]{}\"'«»!؟?*_/\\\\]")
_WS = re.compile(r"\s+")


def normalize_digits(s: str) -> str:
    out: list[str] = []
    for c in s:
        o = ord(c)
        if 0x06F0 <= o <= 0x06F9:  # Persian ۰-۹
            out.append(str(o - 0x06F0))
        elif 0x0660 <= o <= 0x0669:  # Arabic ٠-٩
            out.append(str(o - 0x0660))
        else:
            out.append(c)
    return "".join(out)


def normalize_text(s: str) -> str:
    s = normalize_digits(s)
    s = _YEH.sub("ی", s)
    s = _KAF.sub("ک", s)
    s = _DIACRITICS.sub("", s)
    s = _INVISIBLE.sub(" ", s)
    s = s.lower()
    s = _PUNCT.sub(" ", s)
    s = _WS.sub(" ", s)
    return s.strip()


def tokens(s: str) -> list[str]:
    return [t for t in normalize_text(s).split(" ") if t]


_SLUG_DROP = re.compile(r"[^a-z0-9.+\- ]")
_SLUG_JOIN = re.compile(r"[ .+]+")
_SLUG_DASH = re.compile(r"-+")


def slug(s: str) -> str:
    s = _SLUG_DROP.sub("", normalize_text(s)).strip()
    s = _SLUG_JOIN.sub("-", s)
    s = _SLUG_DASH.sub("-", s)
    return s.strip("-")
