# ma-tool

Control [Music Assistant](https://music-assistant.io) from the command line.
It works the same for you in a terminal, in scripts, and for AI agents.

Each run connects, does one thing, and exits.

## Install

Needs Python 3.13 or newer.

```bash
uv tool install ma-tool
```

Or run it without installing: `uvx ma-tool --help`.

Create a long-lived access token in your Music Assistant user profile, then set:

```bash
export MASS_SERVER=http://music-assistant.local:8095
export MASS_TOKEN=your_token
```

## Use

```bash
ma-tool players                                # All players
ma-tool playing                                # What is on, and where
ma-tool search "blue in green" --type track    # Find music
ma-tool play kitchen "kind of blue" -t album   # Play the best match
ma-tool play kitchen library://album/12        # Play an exact item
ma-tool volume kitchen +5                      # Step the volume
ma-tool transfer kitchen office                # Move the music
```

- Players match on name, part of a name, or id. If several match, nothing happens and you see the choices.
- `play` with a name and no `--type` only plays when one item has exactly that name.
- `-o json` before the command gives short JSON. `--full` after a listing command gives everything the server sent.
- `call` sends any other API command. Your server lists them at `/api-docs`.
- Errors go to stderr with a non-zero exit code.

Run `ma-tool --help` for all commands. [The skill](https://github.com/szsolt/ma-tool/blob/master/skills/ma-tool.md) has more examples.

## AI agents

The skill teaches Claude Code how to use `ma-tool`. To install it:

```bash
git clone https://github.com/szsolt/ma-tool
cd ma-tool
./scripts/install-skill.sh
```

## Secrets

Music Assistant errors and raw data can hold URLs with a login in them.
`ma-tool` masks those, and it never prints your token.
`call` can still return other private data, such as provider settings.

## Development

```bash
uv sync
uv run pytest -n 4
uv run ruff check . && uv run ruff format --check . && uv run mypy ma_tool
```

The tests run against a small fake server, so they never touch your speakers.
