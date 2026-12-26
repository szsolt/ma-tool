"""A small Music Assistant stand-in that speaks the real WebSocket protocol."""

from __future__ import annotations

import asyncio
import json
import threading
from typing import Any

from aiohttp import WSMsgType, web

TOKEN = "good-token"

TRACK = {
    "media_type": "track",
    "name": "Blue Song",
    "uri": "library://track/1",
    "artists": [{"name": "The Testers"}],
    "album": {"name": "Blue Album"},
    "duration": 200,
}


def _player(player_id: str, name: str, **extra: Any) -> dict[str, Any]:
    base = {
        "player_id": player_id,
        "name": name,
        "type": "player",
        "available": True,
        "playback_state": "idle",
        "volume_level": 30,
        "group_volume": 50,
        "group_members": [],
    }
    return base | extra


PLAYERS = [
    _player("id-den", "Den"),
    _player(
        "id-loft",
        "Loft",
        playback_state="playing",
        current_media={"title": "Blue Song", "artist": "The Testers", "uri": "library://track/1"},
    ),
    _player("id-up", "Upstairs Hall", playback_state="playing", synced_to="id-loft"),
    _player("id-member", "Porch", playback_state="playing", active_group="id-loft"),
    _player("id-down", "Downstairs Hall"),
]


class FakeServer:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.url = ""
        self._loop = asyncio.new_event_loop()
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def start(self) -> None:
        self._thread.start()
        assert self._ready.wait(10)

    def stop(self) -> None:
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(10)

    def sent(self, command: str) -> dict[str, Any]:
        return next(args for name, args in self.calls if name == command)

    def _serve(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self._start())
        self._ready.set()
        self._loop.run_forever()

    async def _start(self) -> None:
        web_app = web.Application()
        web_app.router.add_get("/ws", self._ws)
        runner = web.AppRunner(web_app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        self.url = f"http://127.0.0.1:{runner.addresses[0][1]}"

    async def _ws(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_json(
            {
                "server_id": "fake",
                "server_version": "2.11.2",
                "schema_version": 133,
                "min_supported_schema_version": 28,
                "base_url": self.url,
                "homeassistant_addon": False,
                "onboard_done": True,
                "name": "Fake",
                "status": "running",
            }
        )
        async for msg in ws:
            if msg.type is not WSMsgType.TEXT:
                break
            data = json.loads(msg.data)
            await self._answer(ws, data["message_id"], data["command"], data.get("args") or {})
        return ws

    async def _answer(
        self, ws: web.WebSocketResponse, message_id: str, command: str, args: dict[str, Any]
    ) -> None:
        async def ok(result: Any, partial: bool = False) -> None:
            await ws.send_json({"message_id": message_id, "result": result, "partial": partial})

        async def fail(code: int, details: str) -> None:
            await ws.send_json({"message_id": message_id, "error_code": code, "details": details})

        if command == "auth":
            if args["token"] == TOKEN:
                await ok({"authenticated": True})
            else:
                await fail(21, "The access token is invalid.")
            return
        self.calls.append((command, args))
        match command:
            case "players/all":
                # Large results arrive in parts.
                await ok(PLAYERS[:2], partial=True)
                await ok(PLAYERS[2:])
            case "player_queues/get_active_queue":
                leader = "id-loft" if args["player_id"] == "id-up" else args["player_id"]
                queue = {"queue_id": leader, "display_name": "Loft", "state": "playing"}
                await ok(queue | {"items": 9, "current_index": 4, "repeat_mode": "off"})
            case "player_queues/items":
                item = {"queue_item_id": "q", "name": "x", "duration": 200, "media_item": TRACK}
                await ok([item, item])
            case "music/search":
                album = {"media_type": "album", "name": "Blue Song", "uri": "library://album/2"}
                wanted = args["media_types"]
                await ok(
                    {
                        "albums": [album] if "album" in wanted else [],
                        "tracks": [TRACK] if "track" in wanted else [],
                    }
                )
            case "music/sync":
                error = "501 for http://nav.test/rest/x?u=me&s=SALT&t=TOKEN"
                await ok([{"name": "Sync", "id": "1", "status": "failed", "last_error": error}])
            case "test/leak":
                await fail(1, "501 for http://nav.test/rest/x?u=me&s=SALT&t=TOKEN")
            case "test/raw":
                await ok({"url": "http://nav.test/rest/x?u=me&t=TOKEN&size=300"})
            case "test/hang":
                pass
            case "test/denied":
                await fail(22, "Scope missing.")
            case _:
                await ok(None)
