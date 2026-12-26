"""Short views of Music Assistant's large objects.

A raw track runs to kilobytes; a brief is what a person or an agent needs to
pick an item and pass its URI on.
"""

from __future__ import annotations

import time
from typing import Any

from ma_tool.redact import redact_data, redact_text

Data = dict[str, Any]


def _compact(data: Data) -> Data:
    return {k: v for k, v in data.items() if v is not None and v != "" and v != []}


def artist_names(item: Data) -> str | None:
    if names := [a["name"] for a in item.get("artists") or [] if a.get("name")]:
        return ", ".join(names)
    artist = item.get("artist")
    if isinstance(artist, dict):
        artist = artist.get("name")
    return artist or None


def media(item: Data) -> Data:
    album = item.get("album")
    name = item.get("name")
    if name and (version := item.get("version")):
        name = f"{name} ({version})"
    return _compact(
        {
            "type": item.get("media_type"),
            "name": name,
            "artist": artist_names(item),
            "album": album.get("name") if isinstance(album, dict) else album,
            "year": item.get("year"),
            "duration": item.get("duration") or None,
            "favorite": item.get("favorite") or None,
            "uri": item.get("uri"),
        }
    )


def _elapsed(player: Data, now: float) -> int | None:
    """Position right now: the server reports it as of the last update."""
    current = player.get("current_media") or {}
    source = current if current.get("elapsed_time") is not None else player
    elapsed = source.get("elapsed_time")
    if elapsed is None:
        return None
    updated = source.get("elapsed_time_last_updated")
    if player.get("playback_state") == "playing" and updated:
        elapsed += max(0.0, now - updated)
    if duration := current.get("duration"):
        elapsed = min(elapsed, duration)
    return int(elapsed)


def player(item: Data) -> Data:
    members = [m for m in item.get("group_members") or [] if m != item.get("player_id")]
    current = item.get("current_media") or {}
    return _compact(
        {
            "name": item.get("name"),
            "player_id": item.get("player_id"),
            "type": item.get("type"),
            "available": item.get("available"),
            "powered": item.get("powered"),
            "state": item.get("playback_state"),
            "volume": item.get("volume_level"),
            "muted": item.get("volume_muted"),
            "synced_to": item.get("synced_to"),
            "active_group": item.get("active_group"),
            "group_members": members,
            "playing": current.get("title"),
        }
    )


def now_playing(item: Data, now: float | None = None) -> Data:
    current = item.get("current_media") or {}
    return _compact(
        {
            "player": item.get("name"),
            "player_id": item.get("player_id"),
            "state": item.get("playback_state"),
            "title": current.get("title"),
            "artist": current.get("artist"),
            "album": current.get("album"),
            "elapsed": _elapsed(item, time.time() if now is None else now),
            "duration": int(current["duration"]) if current.get("duration") else None,
            "volume": item.get("volume_level"),
            # For an outside source this can be a stream URL with a login in it.
            "uri": redact_data(current.get("uri")),
        }
    )


def queue_item(item: Data, index: int, current_index: int | None) -> Data:
    track = item.get("media_item") or {}
    return _compact(
        {
            "index": index,
            "current": True if index == current_index else None,
            "name": track.get("name") or item.get("name"),
            "artist": artist_names(track),
            "duration": item.get("duration"),
            "queue_item_id": item.get("queue_item_id"),
            "uri": track.get("uri"),
        }
    )


def provider(item: Data) -> Data:
    return _compact(
        {k: item.get(k) for k in ("name", "type", "domain", "instance_id", "available")}
    )


def task(item: Data) -> Data:
    data = {k: item.get(k) for k in ("name", "id", "status", "progress")}
    return _compact({**data, "last_error": redact_text(item.get("last_error") or "")})


def clock(seconds: float | None) -> str:
    if seconds is None:
        return ""
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{secs:02}" if hours else f"{minutes}:{secs:02}"
