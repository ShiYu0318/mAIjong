"""Finished and abandoned rooms leave memory (and Redis) after a while."""

from __future__ import annotations

import asyncio
import time

import pytest
from starlette.websockets import WebSocketDisconnect

from backend.ws.hub import RoomConfig, RoomManager
from tests.backend.test_rooms_ws import create


class Sock:
    async def send_json(self, data: object) -> None:
        pass


def test_sweep_drops_only_finished_and_abandoned_rooms():
    async def run() -> None:
        mgr = RoomManager()

        def room(rid: str, status: str, age: float):
            r = mgr.create(rid, "PRIVATE", RoomConfig(), None)
            r.join(None, "A")
            r.status, r.touched_at = status, time.time() - age
            return r

        room("just-ended", "GAME_END", 60)
        ended = room("ended", "GAME_END", 3600)
        room("playing", "IN_GAME", 36000)
        room("new", "WAITING", 60)
        room("left", "WAITING", 36000)
        busy = room("busy", "WAITING", 0)
        await busy.connect(0, Sock(), busy.nonce(0))
        busy.touched_at -= 36000  # someone has been waiting there for a long time
        assert await mgr.sweep() == 2
        assert set(mgr.rooms) == {"just-ended", "playing", "new", "busy"}
        assert mgr.get_by_code(ended.code) is None and len(mgr.by_code) == 4

    asyncio.run(run())


def test_swept_room_is_deleted_from_redis():
    fakeredis = pytest.importorskip("fakeredis")
    from tests.backend.test_redis_store import make_store

    async def run() -> None:
        store = make_store(fakeredis.FakeServer())
        mgr = RoomManager(store=store)
        room = mgr.create("r", "PRIVATE", RoomConfig(), None)
        room.join(None, "A")
        await asyncio.sleep(0.05)
        assert await store.load("r") is not None
        room._persist()  # a write is still under way when the sweep comes by
        room.touched_at = 0
        assert await mgr.sweep() == 1
        await asyncio.sleep(0.05)
        assert await store.load("r") is None and await store.load_owned() == []

    asyncio.run(run())


def test_the_browser_can_tell_why_it_was_refused(client):
    """The socket is accepted first: otherwise the close code never reaches the page."""
    room = create(client, [None, 1, 1, 1])
    j = client.post(f"/api/v1/rooms/{room['room_id']}/join", json={}).json()
    client.app.state.rooms.rooms.clear()
    for query, code in ((j["ws_token"], 4404), ("bad", 4401)):
        with client.websocket_connect(f"/ws/game/{room['room_id']}?token={query}") as ws, \
                pytest.raises(WebSocketDisconnect) as e:
            ws.receive_json()
        assert e.value.code == code
