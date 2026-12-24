"""Faces of a multi-face card inside one CSV row.

``text`` holds the Oracle text of every face, separated by a line with ``//``, in the
same order as the faces of ``type_line_full`` ("Creature — Elf // Sorcery"). The text of
an instant or sorcery face is read differently, so each face needs its own type.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

FACE_SEPARATOR = "\n//\n"
_SEPARATOR_LINE = re.compile(r"(?:^|\n)//(?:\n|$)")


def join_faces(texts: Sequence[str]) -> str:
    """Text of all the faces; the empty ones are kept so that the positions match."""
    return FACE_SEPARATOR.join(texts) if any(texts) else ""


def split_faces(text: str, type_line: str) -> list[tuple[str, str]]:
    """``(text, type line)`` of each face."""
    texts = _SEPARATOR_LINE.split(text)
    types = type_line.split(" // ")
    if len(texts) == 1:
        return [(text, types[0])]
    return [(part, types[min(i, len(types) - 1)]) for i, part in enumerate(texts)]


def full_type_line(record: Mapping[str, str]) -> str:
    """Type line with every face (``type`` has only the front one)."""
    return record.get("type_line_full") or record.get("type") or ""


def lacks_face_separator(record: Mapping[str, str]) -> bool:
    """True for a multi-face card of a CSV written before the faces were separated."""
    text = (record.get("text") or "").replace("\\n", "\n")
    return (
        " // " in full_type_line(record)
        and bool(text)
        and record.get("layout") != "reversible_card"      # the same card on both sides
        and not _SEPARATOR_LINE.search(text)
    )
