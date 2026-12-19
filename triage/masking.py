"""Shared best-effort redaction for the collector and API."""
import re

_SECRET = re.compile(
    r"""(?i)\b(?:authorization|(?:access|refresh|id|auth)?[_-]?token|password|"""
    r"""(?:client[_-]?)?secret|api[_-]?key)\b["']?[ \t]*[:=]\s*[^\r\n]*"""
)


def clean(text):
    # Mask before flattening so a credential cannot swallow the next log line.
    text = _SECRET.sub("[redacted]", text)
    text = re.sub(r"(?i)\bbearer[ \t]+[^\s]+", "[redacted]", text)
    text = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "[ip]", text)
    return " ".join(text.split())[:1200]


