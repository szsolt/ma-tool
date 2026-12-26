from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Iterator

import pytest

from tests.fake_server import TOKEN, FakeServer


@pytest.fixture
def server() -> Iterator[FakeServer]:
    fake = FakeServer()
    fake.start()
    yield fake
    fake.stop()


def cli(server: FakeServer, *args: str, token: str = TOKEN) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ, MASS_SERVER=server.url, MASS_TOKEN=token, NO_COLOR="1")
    command = [sys.executable, "-m", "ma_tool.cli", *args]
    return subprocess.run(command, capture_output=True, text=True, env=env, timeout=30)


def cli_json(server: FakeServer, *args: str) -> object:
    result = cli(server, "-o", "json", *args)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_players_joins_partial_results(server: FakeServer) -> None:
    rows = cli_json(server, "players")
    assert [r["name"] for r in rows] == [
        "Den",
        "Downstairs Hall",
        "Loft",
        "Porch",
        "Upstairs Hall",
    ]


def test_playing_leaves_out_followers(server: FakeServer) -> None:
    assert [r["player"] for r in cli_json(server, "playing")] == ["Loft"]


def test_play_uri_goes_to_the_leaders_queue(server: FakeServer) -> None:
    result = cli_json(server, "play", "upstairs", "library://track/1", "-e", "next")
    assert result["shared_queue"] == "Loft"
    assert server.sent("player_queues/play_media") == {
        "queue_id": "id-loft",
        "media": "library://track/1",
        "option": "next",
    }


def test_play_ambiguous_name_plays_nothing(server: FakeServer) -> None:
    result = cli(server, "play", "den", "blue song")
    assert result.returncode == 1
    assert result.stdout == ""
    assert "library://track/1" in result.stderr and "library://album/2" in result.stderr
    assert "player_queues/play_media" not in [c for c, _ in server.calls]


def test_play_with_type(server: FakeServer) -> None:
    result = cli_json(server, "play", "den", "blue song", "--type", "album")
    assert result["item"]["uri"] == "library://album/2"
    assert server.sent("player_queues/play_media")["media"] == "library://album/2"


def test_play_dry_run_sends_nothing(server: FakeServer) -> None:
    assert cli_json(server, "play", "den", "blue song", "-t", "track", "--dry-run")["dry_run"]
    assert "player_queues/play_media" not in [c for c, _ in server.calls]


@pytest.mark.parametrize(
    ("args", "command", "level"),
    [
        (["den", "40"], "volume_set", 40),
        (["den", "+5"], "volume_set", 35),
        (["den", "-5"], "volume_set", 25),
        (["den", "-5", "--group"], "group_volume", 45),
    ],
)
def test_volume(server: FakeServer, args: list[str], command: str, level: int) -> None:
    cli_json(server, "volume", *args)
    assert server.sent(f"players/cmd/{command}")["volume_level"] == level


def test_ambiguous_player_sends_nothing(server: FakeServer) -> None:
    result = cli(server, "stop", "hall")
    assert result.returncode == 1
    assert "Upstairs Hall" in result.stderr and "Downstairs Hall" in result.stderr
    assert [c for c, _ in server.calls] == ["players/all"]


@pytest.mark.parametrize(
    ("args", "command", "expected"),
    [
        (["pause", "den"], "players/cmd/pause", {}),
        (["resume", "den"], "players/cmd/play", {}),
        (["stop", "den"], "players/cmd/stop", {}),
        (["next", "den"], "players/cmd/next", {}),
        (["previous", "den"], "players/cmd/previous", {}),
        (["seek", "den", "1:30"], "players/cmd/seek", {"position": 90}),
        (["mute", "den"], "players/cmd/volume_mute", {"muted": True}),
        (["mute", "den", "off"], "players/cmd/volume_mute", {"muted": False}),
        (["power", "den", "off"], "players/cmd/power", {"powered": False}),
        (["shuffle", "den", "on"], "players/cmd/shuffle", {"shuffle_enabled": True}),
        (["repeat", "den", "all"], "players/cmd/repeat", {"repeat_mode": "all"}),
        (["ungroup", "den"], "players/cmd/ungroup", {}),
    ],
)
def test_player_commands(
    server: FakeServer, args: list[str], command: str, expected: dict[str, object]
) -> None:
    assert cli_json(server, *args)["ok"] is True
    assert server.sent(command) == {"player_id": "id-den", **expected}


def test_group_and_transfer(server: FakeServer) -> None:
    cli_json(server, "group", "den", "loft", "upstairs")
    assert server.sent("players/cmd/set_members") == {
        "target_player": "id-den",
        "player_ids_to_add": ["id-loft", "id-up"],
    }
    cli_json(server, "transfer", "upstairs", "den")
    assert server.sent("player_queues/transfer") == {
        "source_queue_id": "id-loft",
        "target_queue_id": "id-den",
    }


def test_transfer_within_a_group_is_refused(server: FakeServer) -> None:
    result = cli(server, "transfer", "upstairs", "loft")
    assert result.returncode == 1 and "already share" in result.stderr
    assert "player_queues/transfer" not in [c for c, _ in server.calls]


def test_queue_starts_at_the_current_item(server: FakeServer) -> None:
    result = cli_json(server, "queue", "loft")
    assert server.sent("player_queues/items")["offset"] == 4
    assert [(i["index"], i.get("current")) for i in result["items"]] == [(4, True), (5, None)]


def test_human_output(server: FakeServer) -> None:
    result = cli(server, "queue", "loft")
    assert result.returncode == 0, result.stderr
    assert "Blue Song" in result.stdout and "3:20" in result.stdout


@pytest.mark.parametrize("verbose", [[], ["-v"]])
def test_token_and_upstream_logins_never_show(server: FakeServer, verbose: list[str]) -> None:
    error = cli(server, *verbose, "call", "test/leak")
    assert error.returncode == 1
    raw = cli(server, *verbose, "call", "test/raw")
    assert json.loads(raw.stdout)["url"].endswith("&size=300")
    for text in (error.stdout, error.stderr, raw.stdout, raw.stderr):
        assert not any(secret in text for secret in (TOKEN, "SALT", "t=TOKEN"))


def test_sync_hides_logins_in_task_errors(server: FakeServer) -> None:
    result = cli(server, "-o", "json", "sync")
    assert json.loads(result.stdout)[0]["last_error"].startswith("501 for http://nav.test/rest/x?")
    assert "SALT" not in result.stdout and "TOKEN" not in result.stdout


def test_dry_run_and_clear_name_the_group(server: FakeServer) -> None:
    dry = cli(server, "play", "upstairs", "library://track/1", "--dry-run")
    assert "(group: Loft)" in dry.stdout
    cleared = cli(server, "clear", "upstairs")
    assert "(group: Loft)" in cleared.stdout
    assert server.sent("player_queues/clear") == {"queue_id": "id-loft"}


def test_bad_token(server: FakeServer) -> None:
    result = cli(server, "-v", "players", token="wrong-token")
    assert result.returncode == 1
    assert "MASS_TOKEN" in result.stderr and "wrong-token" not in result.stderr


def test_timeout_and_permission_errors(server: FakeServer) -> None:
    hang = cli(server, "--timeout", "1", "call", "test/hang")
    assert hang.returncode == 1 and "within 1s" in hang.stderr
    denied = cli(server, "call", "test/denied")
    assert denied.returncode == 1 and "may not do this" in denied.stderr


def test_unreachable_server() -> None:
    env = dict(os.environ, MASS_SERVER="http://127.0.0.1:1", MASS_TOKEN="x")
    command = [sys.executable, "-m", "ma_tool.cli", "players"]
    result = subprocess.run(command, capture_output=True, text=True, env=env, timeout=30)
    assert result.returncode == 1
    assert result.stderr.startswith("Error: Cannot talk to Music Assistant")
    assert "Traceback" not in result.stderr
