import html
import re
import unicodedata

import nh3

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_WHITESPACE_RE = re.compile(r"\s+")


def sanitize_plain_text(value: str) -> str:
    """Normalize and strip HTML/scripts/control characters from plain-text inputs.

    Preserves legitimate plain-text characters (e.g. '&', '<', '>') without
    HTML entity double-escaping; output encoding is enforced by Django templates.
    """
    text = unicodedata.normalize("NFC", value or "")
    text = _CONTROL_CHARS_RE.sub(" ", text)

    for _ in range(2):
        cleaned = nh3.clean(text, tags=set(), strip_comments=True)
        unescaped = html.unescape(cleaned)
        if unescaped == text:
            break
        text = unescaped

    return _WHITESPACE_RE.sub(" ", text).strip()
