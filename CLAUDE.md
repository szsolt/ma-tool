# ma-tool

CLI for Music Assistant. `README.md` covers use, `skills/ma-tool.md` is the source of truth for commands.

- `ma_tool/cli.py`: commands. `client.py`: connection and errors. `resolve.py`: name matching. `brief.py`: short output. `redact.py`: masks logins.
- Never enable the `music_assistant_client` logger. Its debug output prints the token.
- Send commands one at a time on a session.
- Every new command needs an example in the skill. `tests/test_docs.py` checks this, and that all examples parse.
- Use made-up player names and hosts in docs and tests.
- Before finishing: `uv run pytest -n 4`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy ma_tool`.
