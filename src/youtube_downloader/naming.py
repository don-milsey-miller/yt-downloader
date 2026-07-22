"""Unicode-aware, Windows-safe snake-case file naming."""

from __future__ import annotations

import hashlib
import re
import unicodedata

WINDOWS_RESERVED_NAMES = {
    "con",
    "prn",
    "aux",
    "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}
MAX_STEM_LENGTH = 80


def snake_case(value: str, *, fallback: str = "video", max_length: int = MAX_STEM_LENGTH) -> str:
    """Return a Unicode-preserving snake-case name safe on Windows."""
    normalized = unicodedata.normalize("NFKC", value).casefold()
    characters: list[str] = []
    previous_was_separator = False

    for character in normalized:
        category = unicodedata.category(character)
        if category[0] in {"L", "N"} or category.startswith("M"):
            characters.append(character)
            previous_was_separator = False
        elif not previous_was_separator:
            characters.append("_")
            previous_was_separator = True

    result = re.sub(r"_+", "_", "".join(characters)).strip("_. ")
    result = result[:max_length].rstrip("_. ") or fallback
    if result in WINDOWS_RESERVED_NAMES:
        result = f"{result}_video"
    return result


def url_fingerprint(url: str, length: int = 8) -> str:
    """Create a stable lowercase suffix for keeping URL directories unique."""
    return hashlib.sha256(url.strip().encode("utf-8")).hexdigest()[:length]


def directory_name(title: str, url: str) -> str:
    return f"{snake_case(title)}_{url_fingerprint(url)}"
