---
name: ma-tool
description: Search, play and control music with the ma-tool CLI for Music Assistant. Use when the user asks what is playing, wants to play, pause, skip or queue music, change speaker volume, group speakers, browse the music library, or check Music Assistant providers. Requires ma-tool (https://github.com/szsolt/ma-tool), or uv to run it via uvx, and MASS_SERVER/MASS_TOKEN set.
---

# ma-tool — Music Assistant CLI

Put `-o json` before the command for structured output. Errors go to stderr with exit code 1.

If `ma-tool` is not on PATH, run it as `uvx ma-tool <args>`. To install it: `uv tool install ma-tool`.

## Rules

- These are real speakers. Only change playback or volume when the user asked for it.
- PLAYER is a name, part of a name, or an id. If it is ambiguous, nothing is sent and the error lists the choices.
- When unsure what a name will match, `search` first and play the URI, or use `play --dry-run`.
- A grouped player shares one queue. `play` and `clear` then act on the whole group, and the output names it.
- After a timeout, check `playing` before you retry. The command may have run.

## Look things up

```bash
ma-tool -o json players                    # Players, state, volume
ma-tool -o json playing                    # What is on, and where
ma-tool -o json queue kitchen              # Queue from the current item on (--all for the start)
ma-tool -o json search "blue in green"     # All sources, 5 per type
ma-tool -o json search "blue" --type track --type album --limit 10 --library
ma-tool -o json library album --search blue --limit 20 --offset 20
ma-tool -o json library playlist --favorite
ma-tool -o json recent                     # Played recently
ma-tool -o json providers                  # Music sources, and if they work
ma-tool -o json info                       # Server version
```

Types: `artist`, `album`, `track`, `playlist`, `radio`, `audiobook`, `podcast`.
Listing commands return short items. Add `--full` for all fields, but it is large.

## Play and control

```bash
ma-tool play kitchen library://album/12                 # Exact item
ma-tool play kitchen "kind of blue" --type album        # Best match of that type
ma-tool play kitchen "kind of blue" -t album --dry-run  # Only show the match
ma-tool play kitchen library://track/7 --enqueue next   # play, replace, next, replace_next, add
ma-tool play kitchen library://playlist/3 --shuffle
ma-tool pause kitchen
ma-tool resume kitchen
ma-tool stop kitchen
ma-tool next kitchen
ma-tool previous kitchen
ma-tool seek kitchen 1:30
ma-tool volume kitchen 25                               # Or +5 / -5
ma-tool volume kitchen -5 --group                       # The whole group
ma-tool mute kitchen                                    # "mute kitchen off" to unmute
ma-tool power kitchen off
ma-tool shuffle kitchen on
ma-tool repeat kitchen all                              # off, one, all
ma-tool clear kitchen                                   # Empties the queue and stops
ma-tool transfer kitchen office                         # Move the music
ma-tool group kitchen office den                        # office and den follow kitchen
ma-tool ungroup office
```

## Everything else

```bash
ma-tool sync --type album                               # Refresh the library in the background
ma-tool call players/get '{"player_id": "abc"}'         # Any API command, raw answer
```

Useful commands for `call`:

| Command | Arguments |
|---|---|
| `music/item_by_uri` | `uri` |
| `music/albums/album_tracks` | `item_id`, `provider_instance_id_or_domain` |
| `music/playlists/playlist_tracks` | `item_id`, `provider_instance_id_or_domain` |
| `music/favorites/add_item` | `item` (a URI) |
| `music/playlists/create_playlist` | `name` |
| `player_queues/save_as_playlist` | `queue_id`, `name` |
| `players/sleep_timer/set` | `player_id`, `seconds` |
| `players/cmd/play_announcement` | `player_id`, `message` or `url` |
| `tasks/list` | none |

`library://album/12` means item id `12` on provider `library`.
The server lists every command at `/api-docs`. That page may need a browser login; if you cannot open it, ask the user.
Ask the user before commands that delete or change settings.
