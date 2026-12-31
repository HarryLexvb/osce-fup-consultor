"""Makes provider text safe to put in a spreadsheet cell."""

import re

from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

# Includes the full-width forms of = + - @.
_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r", "\n", "\uff1d", "\uff0b", "\uff0d", "\uff20")
_SIGNED_NUMBER = re.compile(r"[+-][0-9 ]*[0-9]")


def safe_cell(value: object) -> object:
    """Numbers pass through; text that a spreadsheet could run is prefixed with '."""
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return value
    text = ILLEGAL_CHARACTERS_RE.sub("", str(value))
    if text.startswith(_FORMULA_STARTS) and not _SIGNED_NUMBER.fullmatch(text):
        return "'" + text
    return text
