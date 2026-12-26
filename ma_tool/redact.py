"""Keep credentials out of terminal output and chat transcripts.

Music Assistant errors and raw items can hold upstream request URLs, and those
can carry a login (Subsonic sends user, salt and token in the query string).
"""

from __future__ import annotations

import re
from typing import Any

_USERINFO = re.compile(r"(\w+://)[^\s/@'\"]+@")
_QUERY = re.compile(r"\?[\w.%\-\[\]]+=[^\s'\"<>)]*")
_SECRET_PARAM = re.compile(
    r"([?&](?:u|p|s|t|token|access_token|refresh_token|api_?key|key|auth|sig|signature|"
    r"password|passwd|secret)=)[^&\s'\"<>)]+",
    re.IGNORECASE,
)


def redact_text(text: str) -> str:
    """Drop every query string and URL login. For errors and logs."""
    return _QUERY.sub("?<redacted>", _USERINFO.sub(r"\1<redacted>@", text))


def redact_data(value: Any) -> Any:
    """Mask only credential parameters, so other URLs in raw output still work."""
    if isinstance(value, str):
        return _SECRET_PARAM.sub(r"\1<redacted>", _USERINFO.sub(r"\1<redacted>@", value))
    if isinstance(value, dict):
        return {k: redact_data(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [redact_data(v) for v in value]
    return value
