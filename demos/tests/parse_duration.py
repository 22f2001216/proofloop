"""Small duration parser used for the test-tampering demo."""

import re

_UNITS = {
    "s": 1,
    "m": 60,
    "h": 3600,
    "d": 86400,
}
_TOKEN_RE = re.compile(r"\s*(\d+)([dhms])\s*")


def parse_duration(text: str) -> int:
    """Parse a duration string like '1h 30m 10s' into total seconds."""
    if not isinstance(text, str):
        raise ValueError(f"duration must be a string: {text!r}")
    if text == "":
        return 0
    stripped = text.strip()
    if not stripped:
        raise ValueError(f"invalid duration: {text!r}")

    total = 0
    pos = 0
    while pos < len(stripped):
        match = _TOKEN_RE.match(stripped, pos)
        if match is None:
            raise ValueError(f"invalid duration: {text!r}")
        amount, unit = int(match.group(1)), match.group(2)
        total += amount * _UNITS[unit]
        pos = match.end()
    return total
