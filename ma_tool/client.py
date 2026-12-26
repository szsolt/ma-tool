from __future__ import annotations

import asyncio
import json
import logging
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from aiohttp import ClientError
from music_assistant_client import MusicAssistantClient
from music_assistant_client.exceptions import MusicAssistantClientException
from music_assistant_models.errors import (
    AuthenticationFailed,
    AuthenticationRequired,
    InsufficientPermissions,
    InvalidToken,
    MusicAssistantError,
)

from ma_tool.errors import ToolError
from ma_tool.redact import redact_text

# The client's debug log prints the access token, and its error log repeats what
# is raised anyway. Verbose output comes from Session.send instead.
logging.getLogger("music_assistant_client").disabled = True
logging.getLogger("music_assistant_client.connection").disabled = True


class Session:
    """One open connection. Commands must run one at a time.

    Without the client's listener each command reads the socket itself, so
    concurrent sends would take each other's replies.
    """

    def __init__(self, client: MusicAssistantClient, verbose: bool) -> None:
        self._client = client
        self._verbose = verbose

    @property
    def server_info(self) -> dict[str, Any]:
        info = self._client.server_info
        return dict(info.to_dict()) if info else {}

    async def send(self, command: str, **args: Any) -> Any:
        args = {k: v for k, v in args.items() if v is not None}
        if self._verbose:
            print(redact_text(f"-> {command} {json.dumps(args)}"), file=sys.stderr)
        # Not send_command(command, **args): an argument called "command" or
        # "require_schema" would collide with its own parameters.
        if clash := {"command", "require_schema"} & args.keys():
            raise ToolError(f"Unsupported argument name: {', '.join(sorted(clash))}")
        return await self._client.send_command(command, **args)


@asynccontextmanager
async def connect(
    url: str, token: str, *, timeout: float, verbose: bool = False
) -> AsyncIterator[Session]:
    """Open a session, turning every expected failure into a ToolError."""
    try:
        # The client has no receive timeout of its own, so a silent server would hang.
        async with asyncio.timeout(timeout):
            async with MusicAssistantClient(url, None, token=token) as client:
                yield Session(client, verbose)
    except TimeoutError as err:
        raise ToolError(
            f"No answer from Music Assistant within {timeout:g}s. "
            "A command that was already sent may still have run."
        ) from err
    except (AuthenticationFailed, AuthenticationRequired, InvalidToken) as err:
        raise ToolError(f"Login failed: {redact_text(str(err))} Check MASS_TOKEN.") from err
    except InsufficientPermissions as err:
        raise ToolError(f"The token's user may not do this: {redact_text(str(err))}") from err
    except MusicAssistantError as err:
        raise ToolError(redact_text(str(err)) or type(err).__name__) from err
    except (MusicAssistantClientException, ClientError, OSError) as err:
        detail = redact_text(str(err)) or type(err).__name__
        raise ToolError(f"Cannot talk to Music Assistant: {detail}") from err
