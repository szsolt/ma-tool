from __future__ import annotations

import re
import shlex
from pathlib import Path

import pytest
import typer

from ma_tool.cli import app

ROOT = Path(__file__).parent.parent
CLI = typer.main.get_command(app)


def examples(*docs: str) -> list[str]:
    found = []
    for doc in docs:
        for block in re.findall(r"```bash\n(.*?)```", (ROOT / doc).read_text(), re.S):
            found += [line for line in block.splitlines() if line.startswith("ma-tool ")]
    return found


@pytest.mark.parametrize("line", examples("README.md", "skills/ma-tool.md"))
def test_example_parses(line: str) -> None:
    args = shlex.split(line, comments=True)[1:]
    with CLI.make_context("ma-tool", args) as ctx:
        name, command, rest = CLI.resolve_command(ctx, [*ctx._protected_args, *ctx.args])
        command.make_context(name, rest, parent=ctx)


def test_every_command_is_in_the_skill() -> None:
    lines = examples("skills/ma-tool.md")
    used = {shlex.split(e.replace("-o json ", ""), comments=True)[1] for e in lines}
    assert used == set(CLI.commands)
