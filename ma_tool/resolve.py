"""Turn what the user typed into one exact player, item, volume or position.

Guessing wrong here plays music in the wrong room, so anything ambiguous is an
error that lists the choices.
"""

from __future__ import annotations

import re
from typing import Any

from ma_tool.brief import artist_names
from ma_tool.errors import ToolError

Data = dict[str, Any]

_URI = re.compile(r"^[A-Za-z][\w.+-]*://\S")
_CLOCK = re.compile(r"^(?:(\d+):)?(\d{1,2}):(\d{2})$")


def _fold(text: str) -> str:
    return text.replace("\u2019", "'").strip().casefold()


def is_uri(text: str) -> bool:
    return bool(_URI.match(text))


def find_player(players: list[Data], wanted: str) -> Data:
    """Match on id, then full name, then part of a name."""
    if exact := [p for p in players if p["player_id"] == wanted]:
        return exact[0]
    needle = _fold(wanted)
    if not needle:
        raise ToolError("The player name is empty.")
    matches = [p for p in players if _fold(p["name"]) == needle]
    matches = matches or [p for p in players if needle in _fold(p["name"])]
    if len(matches) == 1:
        return matches[0]
    shown = matches or players
    names = "\n".join(f"  {p['name']}  [{p['player_id']}]" for p in shown)
    if matches:
        raise ToolError(f"'{wanted}' matches several players. Use the full name or id:\n{names}")
    raise ToolError(f"No player matches '{wanted}'. Players:\n{names or '  (none)'}")


def _describe(item: Data) -> str:
    artist = artist_names(item)
    by = f" by {artist}" if artist else ""
    return f"  {item.get('media_type')}: {item.get('name')}{by}  {item.get('uri')}"


def pick_media(items: list[Data], query: str, *, typed: bool) -> Data:
    """Choose what to play for a text query.

    With a media type given the top hit is good enough. Without one, only a
    single exact name counts: the same words are often a song, album and artist.
    """
    if not items:
        raise ToolError(f"Nothing found for '{query}'.")
    exact = [i for i in items if _fold(i.get("name") or "") == _fold(query)]
    in_library = [i for i in exact if str(i.get("uri", "")).startswith("library://")]
    if typed:
        return (in_library or exact or items)[0]
    for group in (exact, in_library):
        if len(group) == 1:
            return group[0]
    choices = "\n".join(_describe(i) for i in (exact or items)[:15])
    raise ToolError(
        f"'{query}' is not one clear match. Add --type, or play one of these URIs:\n{choices}"
    )


def parse_volume(text: str, current: int | None) -> int:
    """Accept 40, +5 or -5."""
    if not re.fullmatch(r"[+-]?\d{1,3}", text):
        raise ToolError(f"Volume must be 0-100, +N or -N, not '{text}'.")
    value = int(text)
    if text[0] in "+-":
        if current is None:
            raise ToolError("This player reports no volume, so it cannot be changed by a step.")
        return max(0, min(100, current + value))
    if value > 100:
        raise ToolError(f"Volume must be 0-100, not {value}.")
    return value


def parse_position(text: str) -> int:
    """Accept seconds, m:ss or h:mm:ss."""
    if text.isascii() and text.isdigit():
        return int(text)
    if match := _CLOCK.match(text):
        hours, minutes, seconds = (int(part or 0) for part in match.groups())
        if seconds < 60 and (minutes < 60 or not match.group(1)):
            return hours * 3600 + minutes * 60 + seconds
    raise ToolError(f"Position must be seconds, m:ss or h:mm:ss, not '{text}'.")
