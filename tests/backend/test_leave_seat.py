"""Leaving a seat in the waiting room, and what the leaver's old token can still do."""

from __future__ import annotations

import asyncio

import pytest
from starlette.websockets import WebSocketDisconnect

from backend.ws.hub import RoomManager
from tests.backend.conftest import auth, register
from tests.backend.test_rooms_ws import create


def table(client, n: int, host: bool = True):
    """A room with `n` people from distinct accounts; the first one is the host."""
    tokens = [register(client, f"user{i}") for i in range(n)]
    room = create(client, [None] * 4, tokens[0][0] if host else None)
    base = f"/api/v1/rooms/{room['room_id']}"
    joins = [client.post(f"{base}/join", json={}, headers=auth(t)).json() for t, _ in tokens]
    return base, f"/ws/game/{room['room_id']}?token=", tokens, joins


def leave(client, base: str, j: dict):
    return client.post(f"{base}/leave", json={"ws_token": j["ws_token"]})


def test_leaving_frees_the_seat_and_passes_the_host_on(client):
    base, ws_url, tokens, joins = table(client, 2)
    with client.websocket_connect(ws_url + joins[1]["ws_token"]) as other:
        other.receive_json()
        r = leave(client, base, joins[0])
        assert r.status_code == 200, r.text
        while (msg := other.receive_json())["type"] != "ROOM_STATE" or msg["payload"]["seats"][0]:
            pass
        assert msg["payload"]["host_id"] == tokens[1][1]["id"]
    # the old host is a guest now; the new one can start
    assert client.post(f"{base}/start", headers=auth(tokens[0][0])).status_code == 403
    assert client.post(f"{base}/start", headers=auth(tokens[1][0])).status_code == 200


def test_the_last_one_out_leaves_a_table_anyone_can_use_until_it_is_swept(client):
    base, _, tokens, joins = table(client, 1)
    assert leave(client, base, joins[0]).json()["host_id"] is None
    mgr: RoomManager = client.app.state.rooms
    room = mgr.get(joins[0]["room"]["room_id"])
    assert room is not None
    assert asyncio.run(mgr.sweep(room.touched_at + 1801)) == 1
    assert client.get(base).status_code == 404


def test_an_old_token_cannot_act_for_the_next_person(client):
    base, ws_url, _, joins = table(client, 1, host=False)
    old = joins[0]
    with client.websocket_connect(ws_url + old["ws_token"]) as ws, \
            pytest.raises(WebSocketDisconnect) as e:
        assert leave(client, base, old).status_code == 200
        while True:  # an open tab is cut off as well
            ws.receive_json()
    assert e.value.code == 4403
    new = client.post(f"{base}/join", json={"name": "next", "seat": old["seat"]}).json()
    assert new["seat"] == old["seat"]
    with client.websocket_connect(ws_url + old["ws_token"]) as ws, \
            pytest.raises(WebSocketDisconnect) as e:
        ws.receive_json()
    assert e.value.code == 4403
    assert leave(client, base, old).status_code == 403  # nor push them out
    assert client.get(base).json()["seats"][old["seat"]]["name"] == "next"
    with client.websocket_connect(ws_url + new["ws_token"]) as ws:
        assert ws.receive_json()["type"] == "JOINED"
        # once an AI or anyone else holds the seat the old token still opens nothing
        assert client.post(f"{base}/start").status_code == 200
        with client.websocket_connect(ws_url + old["ws_token"]) as stale, \
                pytest.raises(WebSocketDisconnect):
            stale.receive_json()


def test_leaving_is_refused_after_the_start_or_with_someone_elses_token(client):
    base, _, _, joins = table(client, 1, host=False)
    other_base, _, _, _ = table_of_guests(client)
    assert leave(client, other_base, joins[0]).status_code == 403
    assert client.post(f"{base}/leave", json={"ws_token": "junk"}).status_code == 401
    client.post(f"{base}/start")
    r = leave(client, base, joins[0])
    assert r.status_code == 409 and r.json()["detail"] == "cannot leave a started game"


def table_of_guests(client):
    room = create(client, [None] * 4)
    base = f"/api/v1/rooms/{room['room_id']}"
    return base, None, None, [client.post(f"{base}/join", json={"name": "g"}).json()]


def test_closing_late_does_not_mark_the_next_person_away():
    from backend.ws.hub import RoomConfig
    from tests.backend.test_result_resync import Sock

    async def run() -> None:
        room = RoomManager().create("r", "PRIVATE", RoomConfig(), None)
        old = Sock()
        await room.connect(room.join(None, "A"), old, room.nonce(0))
        await room.leave(0, room.nonce(0))
        room.join(None, "B", 0)
        await room.disconnect(0, old)  # A's connection ends only now
        assert room.seats[0].name == "B" and room.seats[0].disconnected_at is None
        assert not room.holds(0, old)

    asyncio.run(run())


def test_a_quick_match_everyone_left_is_dropped():
    from backend.ws.hub import RoomConfig

    async def run() -> None:
        mgr = RoomManager()
        room = mgr.create("q", "QUICK", RoomConfig(quick_wait=0.1), None)
        room.rate(room.join(None, "A"), 1900.0)
        await mgr.schedule_quick_start(room)
        assert mgr.find_quick(1900.0) is room
        await room.leave(0, room.nonce(0))
        assert room.quick_ratings == [] and mgr.find_quick(1900.0) is None
        await asyncio.sleep(0.2)
        assert mgr.rooms == {} and mgr.by_code == {} and room.status == "WAITING"

    asyncio.run(run())


def test_the_seat_survives_a_restart_with_the_same_token():
    fakeredis = pytest.importorskip("fakeredis")
    from backend.ws.hub import RoomConfig
    from tests.backend.test_redis_store import make_store
    from tests.backend.test_result_resync import Sock

    async def run() -> None:
        server = fakeredis.FakeServer()
        first = RoomManager(store=make_store(server))
        room = first.create("r", "PRIVATE", RoomConfig(), None)
        seat = room.join(None, "A")
        nonce = room.nonce(seat)
        await asyncio.sleep(0.05)
        assert nonce and nonce not in str(room.public())
        await first.shutdown()
        second = RoomManager(store=make_store(server))
        await second.restore()
        back = second.get("r")
        assert back is not None
        assert not await back.connect(seat, Sock(), "")
        assert await back.connect(seat, Sock(), nonce)
        await second.shutdown()

    asyncio.run(run())
