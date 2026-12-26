from __future__ import annotations

import pytest

from ma_tool import brief, resolve
from ma_tool.errors import ToolError
from ma_tool.redact import redact_data, redact_text

PLAYERS = [
    {"player_id": "a", "name": "Den"},
    {"player_id": "b", "name": "Den Shelf"},
    {"player_id": "c", "name": "Sam\u2019s Room"},
]


def item(kind: str, name: str, uri: str) -> dict[str, str]:
    return {"media_type": kind, "name": name, "uri": uri}


@pytest.mark.parametrize(
    ("wanted", "expected"), [("b", "b"), ("den", "a"), ("shelf", "b"), ("sam's room", "c")]
)
def test_find_player(wanted: str, expected: str) -> None:
    assert resolve.find_player(PLAYERS, wanted)["player_id"] == expected


@pytest.mark.parametrize("wanted", ["de", "attic", " "])
def test_find_player_refuses_to_guess(wanted: str) -> None:
    with pytest.raises(ToolError):
        resolve.find_player(PLAYERS, wanted)


def test_pick_media_prefers_the_library_copy() -> None:
    items = [item("track", "Blue", "x://track/1"), item("track", "Blue", "library://track/1")]
    assert resolve.pick_media(items, "blue", typed=False)["uri"] == "library://track/1"


def test_pick_media_needs_an_exact_name_without_type() -> None:
    items = [item("track", "Blue Moon", "x://track/1")]
    with pytest.raises(ToolError, match="x://track/1"):
        resolve.pick_media(items, "blue", typed=False)
    assert resolve.pick_media(items, "blue", typed=True)["uri"] == "x://track/1"


def test_is_uri() -> None:
    assert resolve.is_uri("library://album/1")
    assert not resolve.is_uri("AC/DC: Live")


@pytest.mark.parametrize(
    ("text", "current", "expected"), [("0", None, 0), ("+20", 90, 100), ("-20", 5, 0)]
)
def test_parse_volume(text: str, current: int | None, expected: int) -> None:
    assert resolve.parse_volume(text, current) == expected


@pytest.mark.parametrize(("text", "current"), [("101", 1), ("loud", 1), ("+5", None), ("", 1)])
def test_parse_volume_rejects(text: str, current: int | None) -> None:
    with pytest.raises(ToolError):
        resolve.parse_volume(text, current)


@pytest.mark.parametrize(
    ("text", "expected"), [("90", 90), ("1:30", 90), ("1:02:03", 3723), ("75:00", 4500)]
)
def test_parse_position(text: str, expected: int) -> None:
    assert resolve.parse_position(text) == expected


@pytest.mark.parametrize("text", ["1:75", "1:75:00", "-5", "soon"])
def test_parse_position_rejects(text: str) -> None:
    with pytest.raises(ToolError):
        resolve.parse_position(text)


def test_elapsed_moves_on_only_while_playing() -> None:
    player = {
        "name": "Den",
        "playback_state": "playing",
        "current_media": {"title": "x", "duration": 100},
        "elapsed_time": 10,
        "elapsed_time_last_updated": 1000,
    }
    assert brief.now_playing(player, now=1020)["elapsed"] == 30
    assert brief.now_playing(player, now=9999)["elapsed"] == 100
    assert brief.now_playing(player | {"playback_state": "paused"}, now=1020)["elapsed"] == 10


def test_redaction() -> None:
    assert redact_text("GET /rest?u=a&t=b failed") == "GET /rest?<redacted> failed"
    assert redact_text("http://me:pw@host/x") == "http://<redacted>@host/x"
    assert redact_text("What? No.") == "What? No."
    url = "http://h/i?size=3&token=abc"
    assert redact_data({"a": [url]}) == {"a": ["http://h/i?size=3&token=<redacted>"]}
