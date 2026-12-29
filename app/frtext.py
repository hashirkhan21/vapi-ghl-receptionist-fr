"""French text helpers for phone calls.

Speech-to-text usually gives digits ("69003"), but callers also say codes in
words or in pairs: "soixante-neuf zéro zéro trois", "69 0 03", "six neuf zéro
zéro trois". These helpers turn all of those into "69003", and turn slots back
into short spoken French ("mardi 5 janvier à 14 h 30").
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime

_UNITS = {
    "zero": 0, "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7,
    "huit": 8, "neuf": 9, "dix": 10, "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15,
    "seize": 16,
}
_TENS = {"vingt": 20, "vingts": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60, "septante": 70,
         "huitante": 80, "octante": 80, "nonante": 90}

DAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
          "novembre", "décembre"]


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def _words_to_numbers(text: str) -> list[str]:
    """'soixante-neuf zéro zéro trois' -> ['69', '0', '0', '3']. Digits pass through as they are."""
    words = re.split(r"[\s\-,.]+", strip_accents(text.lower()).replace("quatre-vingt", "quatrevingt").replace("quatre vingt", "quatrevingt"))
    out: list[str] = []
    i = 0
    while i < len(words):
        w = words[i]
        if not w or w == "et":
            i += 1
            continue
        if w.isdigit():
            out.append(w)
            i += 1
            continue
        value = None
        if w in ("quatrevingt", "quatrevingts"):
            value = 80
        elif w in _TENS:
            value = _TENS[w]
        if value is not None:
            nxt = words[i + 1] if i + 1 < len(words) else ""
            if nxt == "et" and i + 2 < len(words) and words[i + 2] in ("un", "une", "onze"):
                nxt, i = words[i + 2], i + 1
            if nxt in _UNITS and (value in (60, 80) or _UNITS[nxt] < 10):
                value += _UNITS[nxt]
                i += 1
            out.append(str(value))
            i += 1
            continue
        if w in _UNITS:
            out.append(str(_UNITS[w]))
            i += 1
            continue
        if w in ("dixsept", "dixhuit", "dixneuf"):
            out.append(str(10 + _UNITS[w[3:]]))
        i += 1
    return out


def parse_postal_code(text: str) -> str | None:
    """Return a 5-digit French postal code from what the caller said, or None."""
    if not text:
        return None
    direct = re.search(r"(?<!\d)(\d[\s.]?\d[\s.]?\d[\s.]?\d[\s.]?\d)(?!\d)", text)
    if direct:
        return re.sub(r"\D", "", direct.group(1))
    parts = _words_to_numbers(text)
    joined = ""
    for p in parts:
        # a spoken pair like "soixante-neuf" is two digits, "zéro" is one; keep leading zeros of pairs ("zéro trois" -> 03)
        joined += p
    return joined if re.fullmatch(r"\d{5}", joined) else None


def normalize_fr_phone(text: str) -> str | None:
    """'06 12 34 56 78' or '+33 6 12...' -> '+33612345678'. Returns None if it is not a French number."""
    digits = re.sub(r"\D", "", text or "")
    if digits.startswith("0033"):
        digits = digits[4:]
    elif digits.startswith("33") and len(digits) == 11:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 10:
        digits = digits[1:]
    return "+33" + digits if len(digits) == 9 and digits[0] in "123456789" else None


def spoken_slot(dt: datetime) -> str:
    """datetime -> 'mardi 5 janvier à 14 h 30' (or 'à 9 h')."""
    minutes = f" {dt.minute:02d}" if dt.minute else ""
    day = "1er" if dt.day == 1 else str(dt.day)
    return f"{DAYS[dt.weekday()]} {day} {MONTHS[dt.month - 1]} à {dt.hour} h{minutes}"


PRICE_PATTERN = re.compile(
    r"(\d[\d\s.,]*\s?(€|euros?\b|eur\b))"
    r"|(\b(cents?|mille|dix|vingt|trente|quarante|cinquante|soixante|quatre-vingts?)\s+(euros?|€))",
    re.I,
)


def mentions_price(text: str) -> bool:
    """True when a sentence states an amount in euros. Used by the scorer and as a last guard."""
    return bool(PRICE_PATTERN.search(text or ""))
