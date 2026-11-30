"""Make text safe for the UVL grammar (and for any file encoding).

Findings (probed against the UVL lexer):

* inside a quoted feature name only ``"`` and ``.`` are rejected;
* inside a single-quoted attribute string only ``'`` is rejected;
* non-ASCII characters (typographic quotes, dashes, ``\u221e``...) are accepted by
  some parser versions, but they break on readers that open the file with a
  locale encoding (cp1252 cannot even *write* ``\u221e``).

All generated ``.uvl`` files are therefore pure ASCII.
"""

from __future__ import annotations

import re
import unicodedata

_TRANSLATION = {
    "\u2019": "", "\u2018": "", "'": "",        # apostrophes (cannot appear in '...')
    "\u201c": '"', "\u201d": '"',               # curly double quotes
    "\u2013": "-", "\u2014": "-", "\u2212": "-",
    "\u2026": "...", "\u2022": "*", "\u00a0": " ",
    "\u00b2": "^2", "\u221e": "infinity",
}


def ascii_text(text: str) -> str:
    """Transliterate to ASCII (NFKD, then drop what is left)."""
    mapped = "".join(_TRANSLATION.get(ch, ch) for ch in text)
    decomposed = unicodedata.normalize("NFKD", mapped)
    return decomposed.encode("ascii", "ignore").decode("ascii")


def attribute_string(text: str) -> str:
    """Value of a ``{doc '...'}`` attribute: ASCII, one line, no quote."""
    return re.sub(r"\s+", " ", ascii_text(text)).strip()


def feature_name(name: str) -> str:
    """Quoted-identifier-safe feature name: ASCII, no ``"`` and no ``.``."""
    cleaned = ascii_text(name).replace('"', "").replace(".", "")
    return re.sub(r"\s+", " ", cleaned).strip()


def is_ascii(text: str) -> bool:
    return text.isascii()
