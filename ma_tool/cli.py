from __future__ import annotations

import asyncio
import json
import os
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Annotated, Any

import typer

from ma_tool import __version__, brief, resolve
from ma_tool.errors import ToolError
from ma_tool.redact import redact_data

if TYPE_CHECKING:
    from ma_tool.client import Session

Data = dict[str, Any]


class OutputFormat(StrEnum):
    human = "human"
    json = "json"


class Media(StrEnum):
    artist = "artist"
    album = "album"
    track = "track"
    playlist = "playlist"
    radio = "radio"
    audiobook = "audiobook"
    podcast = "podcast"


class Enqueue(StrEnum):
    PLAY = "play"
    REPLACE = "replace"
    NEXT = "next"
    REPLACE_NEXT = "replace_next"
    ADD = "add"


class Repeat(StrEnum):
    off = "off"
    one = "one"
    all = "all"


class OnOff(StrEnum):
    on = "on"
    off = "off"


@dataclass
class State:
    output: OutputFormat = OutputFormat.human
    verbose: bool = False
    timeout: float = 30


state = State()

app = typer.Typer(
    name="ma-tool",
    help="Control Music Assistant from the command line. Made for people and AI agents.",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)

PlayerArg = Annotated[str, typer.Argument(help="Player name, part of a name, or id")]
LimitOpt = Annotated[int, typer.Option("--limit", "-n", min=1, help="Most items to show")]
FullOpt = Annotated[bool, typer.Option("--full", help="Print the server's full JSON")]


def get_config() -> tuple[str, str]:
    url = os.environ.get("MASS_SERVER", "")
    token = os.environ.get("MASS_TOKEN", "")
    missing = []
    if not url:
        missing.append("  MASS_SERVER  (e.g. http://music-assistant.local:8095)")
    if not token:
        missing.append("  MASS_TOKEN   (a long-lived token from your Music Assistant user profile)")
    if missing:
        raise ToolError("Missing environment variables:\n" + "\n".join(missing))
    return url, token


def run[T](action: Callable[[Session], Awaitable[T]]) -> T:
    # Imported here so --help does not wait for the client library.
    from ma_tool.client import connect

    url, token = get_config()

    async def _run() -> T:
        async with connect(url, token, timeout=state.timeout, verbose=state.verbose) as session:
            return await action(session)

    return asyncio.run(_run())


def print_json(data: Any) -> None:
    typer.echo(json.dumps(data, indent=2, ensure_ascii=False, default=str))


def print_table(rows: list[Data], columns: list[str]) -> None:
    if not rows:
        typer.echo("No results.")
        return

    def cell(row: Data, column: str) -> str:
        value = row.get(column)
        if value is None:
            return ""
        if isinstance(value, bool):
            return "yes" if value else "no"
        if column in ("duration", "elapsed"):
            return brief.clock(value)
        return str(value).replace("\n", " ")

    def clip(text: str, column: str) -> str:
        # A cut-off id or URI is useless, so those are always shown whole.
        keep = column == "uri" or column.endswith("id")
        return text if keep or len(text) <= 50 else text[:49] + "…"

    columns = [c for c in columns if any(cell(r, c) for r in rows)]
    table = [[clip(cell(r, c), c) for c in columns] for r in rows]
    widths = [max(len(c), *(len(r[i]) for r in table)) for i, c in enumerate(columns)]
    heading = [c.replace("_", " ").upper() for c in columns]
    for line in [heading, ["─" * w for w in widths], *table]:
        typer.echo("  ".join(v.ljust(w) for v, w in zip(line, widths, strict=True)).rstrip())


def show(raw: Any, rows: list[Data], columns: list[str], *, full: bool = False) -> None:
    if full:
        print_json(redact_data(raw))
    elif state.output is OutputFormat.json:
        print_json(rows)
    else:
        print_table(rows, columns)


def done(message: str, **details: Any) -> None:
    if state.output is OutputFormat.json:
        print_json({"ok": True, **{k: v for k, v in details.items() if v is not None}})
    else:
        typer.echo(message)


async def get_player(session: Session, wanted: str) -> Data:
    return resolve.find_player(await session.send("players/all"), wanted)


async def get_queue(session: Session, player: Data) -> Data | None:
    """The queue a player follows, which for a grouped player is its leader's."""
    queue: Data | None = await session.send(
        "player_queues/get_active_queue", player_id=player["player_id"]
    )
    return queue


async def queue_id_for(session: Session, player: Data) -> str:
    queue = await get_queue(session, player)
    return str(queue["queue_id"] if queue else player["player_id"])


async def get_target(session: Session, wanted: str) -> tuple[Data, str, str | None]:
    """A player, its queue id, and the queue's name if it belongs to someone else."""
    player = await get_player(session, wanted)
    queue = await get_queue(session, player)
    if queue is None or queue["queue_id"] == player["player_id"]:
        return player, player["player_id"], None
    return player, queue["queue_id"], queue.get("display_name") or queue["queue_id"]


def player_command(wanted: str, command: str, message: str, **args: Any) -> None:
    async def action(session: Session) -> Data:
        player = await get_player(session, wanted)
        await session.send(f"players/cmd/{command}", player_id=player["player_id"], **args)
        return player

    player = run(action)
    done(
        message.format(name=player["name"]),
        action=command,
        player=player["name"],
        player_id=player["player_id"],
        **args,
    )


def _version(value: bool) -> None:
    if value:
        typer.echo(f"ma-tool {__version__}")
        raise typer.Exit()


@app.callback()
def options(
    output: Annotated[
        OutputFormat, typer.Option("--output", "-o", help="Output format")
    ] = OutputFormat.human,
    verbose: Annotated[
        bool, typer.Option("--verbose", "-v", help="Show the commands sent, on stderr")
    ] = False,
    timeout: Annotated[
        float, typer.Option("--timeout", min=1, help="Seconds to wait for the server")
    ] = 30,
    version: Annotated[
        bool, typer.Option("--version", callback=_version, is_eager=True, help="Show the version")
    ] = False,
) -> None:
    state.output = output
    state.verbose = verbose
    state.timeout = timeout


# --- Look things up --------------------------------------------------------


@app.command()
def info() -> None:
    """Show the server's version and address."""

    async def action(session: Session) -> Data:
        return session.server_info

    data = run(action)
    if state.output is OutputFormat.json:
        print_json(data)
        return
    for key in ("name", "server_version", "schema_version", "base_url", "status"):
        if data.get(key) is not None:
            typer.echo(f"{key}: {data[key]}")


@app.command()
def players(full: FullOpt = False) -> None:
    """List players with their state and volume."""
    raw = run(lambda s: s.send("players/all"))
    rows = sorted((brief.player(p) for p in raw), key=lambda r: r["name"].casefold())
    columns = ["name", "state", "volume", "muted", "powered", "available", "playing", "player_id"]
    show(raw, rows, columns, full=full)


@app.command()
def playing(full: FullOpt = False) -> None:
    """Show what is playing or paused, and where."""
    active = [
        p
        for p in run(lambda s: s.send("players/all"))
        if p.get("playback_state") in ("playing", "paused")
    ]
    # Followers and group members repeat what their leader or group reports.
    ids = {p["player_id"] for p in active}
    raw = [
        p
        for p in active
        if not ids & {p.get("synced_to"), p.get("active_group")} - {p["player_id"]}
    ]
    columns = ["player", "state", "title", "artist", "album", "elapsed", "duration", "volume"]
    show(raw, [brief.now_playing(p) for p in raw], columns, full=full)


async def search_media(
    session: Session, query: str, types: list[Media] | None, limit: int, library: bool
) -> list[Data]:
    result = await session.send(
        "music/search",
        search_query=query,
        media_types=[t.value for t in types or Media],
        limit=limit,
        providers=["library"] if library else None,
    )
    return [item for items in result.values() if isinstance(items, list) for item in items]


@app.command()
def search(
    query: str,
    type_: Annotated[
        list[Media] | None, typer.Option("--type", "-t", help="Only this type (repeatable)")
    ] = None,
    limit: LimitOpt = 5,
    library: Annotated[
        bool, typer.Option("--library", "-l", help="Only search your library")
    ] = False,
    full: FullOpt = False,
) -> None:
    """Search all music sources. --limit counts per type."""
    raw = run(lambda s: search_media(s, query, type_, limit, library))
    show(raw, [brief.media(i) for i in raw], ["type", "name", "artist", "album", "uri"], full=full)


@app.command()
def library(
    type_: Annotated[Media, typer.Argument(metavar="TYPE", help="album, artist, track, ...")],
    find: Annotated[str | None, typer.Option("--search", "-s", help="Filter by text")] = None,
    favorite: Annotated[bool, typer.Option("--favorite", "-f", help="Only your favorites")] = False,
    limit: LimitOpt = 50,
    offset: Annotated[int, typer.Option("--offset", min=0, help="Skip this many")] = 0,
    full: FullOpt = False,
) -> None:
    """List what is in your library."""
    raw = run(
        lambda s: s.send(
            f"music/{type_.value}s/library_items",
            search=find,
            favorite=True if favorite else None,
            limit=limit,
            offset=offset,
        )
    )
    columns = ["name", "artist", "album", "year", "duration", "uri"]
    show(raw, [brief.media(i) for i in raw], columns, full=full)


@app.command()
def recent(limit: LimitOpt = 10, full: FullOpt = False) -> None:
    """List what was played recently."""
    raw = run(lambda s: s.send("music/recently_played_items", limit=limit))
    show(raw, [brief.media(i) for i in raw], ["type", "name", "artist", "uri"], full=full)


@app.command()
def queue(
    player: PlayerArg,
    limit: LimitOpt = 20,
    all_: Annotated[
        bool, typer.Option("--all", help="Start at the top, not at the current item")
    ] = False,
    full: FullOpt = False,
) -> None:
    """Show a player's queue, from the current item on."""

    async def action(session: Session) -> tuple[Data | None, int, list[Data]]:
        active = await get_queue(session, await get_player(session, player))
        if active is None:
            return None, 0, []
        start = 0 if all_ else active.get("current_index") or 0
        items = await session.send(
            "player_queues/items", queue_id=active["queue_id"], limit=limit, offset=start
        )
        return active, start, items

    active, start, items = run(action)
    if active is None:
        raise ToolError(f"'{player}' is not using a Music Assistant queue right now.")
    if full:
        print_json(redact_data({"queue": active, "items": items}))
        return
    current = active.get("current_index")
    rows = [brief.queue_item(item, start + n, current) for n, item in enumerate(items)]
    if state.output is OutputFormat.json:
        keys = ("queue_id", "display_name", "state", "shuffle_enabled", "repeat_mode")
        head = {k: active.get(k) for k in keys}
        print_json({**head, "total": active.get("items"), "items": rows})
        return
    typer.echo(
        f"{active.get('display_name')}: {active.get('state')}, {active.get('items')} items, "
        f"shuffle {'on' if active.get('shuffle_enabled') else 'off'}, "
        f"repeat {active.get('repeat_mode')}\n"
    )
    print_table(rows, ["index", "current", "name", "artist", "duration", "uri"])


@app.command()
def providers(full: FullOpt = False) -> None:
    """List music sources, player types and plugins, and if they work."""
    raw = run(lambda s: s.send("providers"))
    rows = sorted((brief.provider(p) for p in raw), key=lambda r: (r["type"], r["name"]))
    show(raw, rows, ["name", "type", "available", "instance_id"], full=full)


# --- Play and control ------------------------------------------------------


@app.command()
def play(
    player: PlayerArg,
    what: Annotated[str, typer.Argument(help="A URI, or a name to search for")],
    type_: Annotated[
        Media | None, typer.Option("--type", "-t", help="Take the best match of this type")
    ] = None,
    enqueue: Annotated[
        Enqueue | None, typer.Option("--enqueue", "-e", help="How to add it to the queue")
    ] = None,
    shuffle: Annotated[
        bool | None, typer.Option("--shuffle/--no-shuffle", help="Default: leave as it is")
    ] = None,
    library: Annotated[
        bool, typer.Option("--library", "-l", help="Only search your library")
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show what would play, and where")
    ] = False,
) -> None:
    """Play something on a player.

    A name without --type only plays when exactly one item has that name.
    """

    async def action(session: Session) -> tuple[Data, str | None, Data]:
        target, queue_id, shared = await get_target(session, player)
        if resolve.is_uri(what):
            item: Data = {"uri": what}
        else:
            types = [type_] if type_ else None
            found = await search_media(session, what, types, 10, library)
            item = brief.media(resolve.pick_media(found, what, typed=type_ is not None))
        if not dry_run:
            await session.send(
                "player_queues/play_media",
                queue_id=queue_id,
                media=item["uri"],
                option=enqueue.value if enqueue else None,
                shuffle=shuffle,
            )
        return target, shared, item

    target, shared, item = run(action)
    label = str(item.get("name") or item["uri"])
    if artist := item.get("artist"):
        label += f" by {artist}"
    if kind := item.get("type"):
        label += f" ({kind})"
    verb = "Would send" if dry_run else "Sent"
    done(
        f"{verb} to {target['name']}{f' (group: {shared})' if shared else ''}: {label}",
        action="play",
        dry_run=dry_run or None,
        player=target["name"],
        player_id=target["player_id"],
        shared_queue=shared,
        enqueue=enqueue,
        item=item,
    )


@app.command()
def pause(player: PlayerArg) -> None:
    """Pause a player."""
    player_command(player, "pause", "Paused {name}")


@app.command()
def resume(player: PlayerArg) -> None:
    """Continue playing where a player left off."""
    player_command(player, "play", "Resumed {name}")


@app.command()
def stop(player: PlayerArg) -> None:
    """Stop a player."""
    player_command(player, "stop", "Stopped {name}")


@app.command(name="next")
def next_(player: PlayerArg) -> None:
    """Skip to the next track."""
    player_command(player, "next", "Next track on {name}")


@app.command()
def previous(player: PlayerArg) -> None:
    """Go back to the previous track."""
    player_command(player, "previous", "Previous track on {name}")


@app.command()
def seek(
    player: PlayerArg,
    position: Annotated[str, typer.Argument(help="Seconds, m:ss or h:mm:ss")],
) -> None:
    """Jump to a position in the current track."""
    seconds = resolve.parse_position(position)
    message = f"Moved {{name}} to {brief.clock(seconds)}"
    player_command(player, "seek", message, position=seconds)


# ignore_unknown_options lets "-5" through as a value.
@app.command(context_settings={"ignore_unknown_options": True})
def volume(
    player: PlayerArg,
    level: Annotated[str, typer.Argument(help="0-100, or a step such as +5 or -5")],
    group: Annotated[bool, typer.Option("--group", help="Change the player's whole group")] = False,
) -> None:
    """Set the volume, or change it by a step."""

    async def action(session: Session) -> tuple[Data, int]:
        target = await get_player(session, player)
        current = target.get("volume_level")
        if group and target.get("group_volume") is not None:
            current = target["group_volume"]
        new = resolve.parse_volume(level, current)
        command = "group_volume" if group else "volume_set"
        await session.send(
            f"players/cmd/{command}", player_id=target["player_id"], volume_level=new
        )
        return target, new

    target, new = run(action)
    done(
        f"Volume of {target['name']}{' (group)' if group else ''}: {new}",
        action="volume",
        player=target["name"],
        player_id=target["player_id"],
        volume=new,
    )


@app.command()
def mute(player: PlayerArg, to: Annotated[OnOff, typer.Argument()] = OnOff.on) -> None:
    """Mute a player, or unmute it with 'off'."""
    on = to is OnOff.on
    player_command(player, "volume_mute", f"{'Muted' if on else 'Unmuted'} {{name}}", muted=on)


@app.command()
def power(player: PlayerArg, to: Annotated[OnOff, typer.Argument()]) -> None:
    """Turn a player on or off."""
    player_command(player, "power", f"Turned {to.value} {{name}}", powered=to is OnOff.on)


@app.command()
def shuffle(player: PlayerArg, to: Annotated[OnOff, typer.Argument()]) -> None:
    """Turn shuffle on or off."""
    message = f"Shuffle {to.value} on {{name}}"
    player_command(player, "shuffle", message, shuffle_enabled=to is OnOff.on)


@app.command()
def repeat(player: PlayerArg, mode: Annotated[Repeat, typer.Argument()]) -> None:
    """Repeat nothing, one track, or the whole queue."""
    player_command(player, "repeat", f"Repeat {mode.value} on {{name}}", repeat_mode=mode.value)


@app.command()
def clear(player: PlayerArg) -> None:
    """Empty a player's queue, or its group's queue. This also stops it."""

    async def action(session: Session) -> tuple[Data, str | None]:
        target, queue_id, shared = await get_target(session, player)
        await session.send("player_queues/clear", queue_id=queue_id)
        return target, shared

    target, shared = run(action)
    done(
        f"Cleared the queue of {target['name']}{f' (group: {shared})' if shared else ''}",
        action="clear",
        shared_queue=shared,
        player=target["name"],
        player_id=target["player_id"],
    )


@app.command()
def transfer(
    source: Annotated[str, typer.Argument(help="Player to move the queue from")],
    target: Annotated[str, typer.Argument(help="Player to move it to")],
) -> None:
    """Move the music from one player to another."""

    async def action(session: Session) -> tuple[Data, Data]:
        everyone = await session.send("players/all")
        from_ = resolve.find_player(everyone, source)
        to = resolve.find_player(everyone, target)
        source_id = await queue_id_for(session, from_)
        target_id = await queue_id_for(session, to)
        if source_id == target_id:
            raise ToolError(f"{from_['name']} and {to['name']} already share one queue.")
        await session.send(
            "player_queues/transfer", source_queue_id=source_id, target_queue_id=target_id
        )
        return from_, to

    from_, to = run(action)
    done(
        f"Moved the queue from {from_['name']} to {to['name']}",
        action="transfer",
        source=from_["name"],
        target=to["name"],
    )


@app.command()
def group(
    leader: Annotated[str, typer.Argument(help="Player the others follow")],
    members: Annotated[list[str], typer.Argument(help="Players to add")],
) -> None:
    """Make players play together."""

    async def action(session: Session) -> tuple[Data, list[Data]]:
        everyone = await session.send("players/all")
        lead = resolve.find_player(everyone, leader)
        added = [resolve.find_player(everyone, m) for m in members]
        await session.send(
            "players/cmd/set_members",
            target_player=lead["player_id"],
            player_ids_to_add=[m["player_id"] for m in added],
        )
        return lead, added

    lead, added = run(action)
    names = [m["name"] for m in added]
    done(
        f"{', '.join(names)} now follow {lead['name']}",
        action="group",
        leader=lead["name"],
        members=names,
    )


@app.command()
def ungroup(player: PlayerArg) -> None:
    """Take a player out of its group."""
    player_command(player, "ungroup", "{name} left its group")


# --- Everything else -------------------------------------------------------


@app.command()
def sync(
    type_: Annotated[
        list[Media] | None, typer.Option("--type", "-t", help="Only this type (repeatable)")
    ] = None,
    provider: Annotated[
        list[str] | None, typer.Option("--provider", "-p", help="Only this instance id")
    ] = None,
) -> None:
    """Refresh the library from the music sources. Runs in the background."""
    raw = run(
        lambda s: s.send(
            "music/sync",
            media_types=[t.value for t in type_] if type_ else None,
            providers=provider or None,
        )
    )
    show(raw, [brief.task(t) for t in raw or []], ["name", "status", "id"])


@app.command()
def call(
    command: Annotated[str, typer.Argument(help="API command, e.g. players/get")],
    args: Annotated[
        str | None, typer.Argument(help='JSON arguments, e.g. \'{"player_id": "abc"}\'')
    ] = None,
) -> None:
    """Send any Music Assistant API command and print the raw answer.

    Logins inside URLs are masked. The server lists every command at /api-docs.
    """
    try:
        parsed = json.loads(args) if args else {}
    except json.JSONDecodeError as err:
        raise ToolError(f"The arguments are not valid JSON: {err}") from err
    if not isinstance(parsed, dict):
        raise ToolError("The arguments must be a JSON object.")
    print_json(redact_data(run(lambda s: s.send(command, **parsed))))


def main() -> None:
    try:
        app()
    except ToolError as err:
        typer.echo(f"Error: {err}", err=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
