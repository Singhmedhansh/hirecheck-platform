from __future__ import annotations

import logging
import re

_SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|token|secret|password|authorization)(['\"=: ]+)([^\s'\",}]{6,})"),
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"\bAQ\.[0-9A-Za-z_\-]{20,}"),  # Google Cloud / Gemini keys in the newer format
    re.compile(r"\bgsk_[0-9A-Za-z]{20,}"),  # Groq
    re.compile(r"\bsk-or-[0-9A-Za-z_\-]{20,}"),  # OpenRouter
    re.compile(r"\btvly-[0-9A-Za-z_\-]{10,}"),  # Tavily
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{12,}"),
]


class RedactFilter(logging.Filter):
    """Best-effort scrubber so keys and tokens never reach log files."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:
            return True
        redacted = msg
        redacted = _SECRET_PATTERNS[0].sub(r"\1\2[redacted]", redacted)
        for p in _SECRET_PATTERNS[1:]:
            redacted = p.sub("[redacted]", redacted)
        if redacted != msg:
            record.msg, record.args = redacted, ()
        return True


def configure_logging(level: int = logging.INFO) -> None:
    root = logging.getLogger()
    if any(isinstance(f, RedactFilter) for h in root.handlers for f in h.filters):
        return
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    for h in root.handlers:
        h.addFilter(RedactFilter())
    logging.getLogger("httpx").setLevel(logging.WARNING)
