"""Another match with the same people: one new table, a private ticket each."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from backend.security import create_ws_token, decode_token
from backend.ws import hub
from backend.ws.hub import NotSeated, Room, RoomConfig, RoomManager
from engine.match import new_match
from tests.backend.test_result_resync import Sock, until
from tests.backend.test_rooms_ws import create, play_until_game_end

HOST = "host-id"


@pytest.fixture(autouse=True)
def quick_settle(monkeypatch):
    monkeypatch.setattr(hub, "REMATCH_SETTLE", 0.02)


async def finished(mgr: RoomManager, people: int, host: str | None = HOST, **cfg: Any
                   ) -> tuple[Room, list[Sock]]:
    """A finished match of `people` connected humans in seats 0, 1, ... and level 2 bots."""
    levels = [None] * people + [2] * (4 - people)
    room = mgr.create("old", "PRIVATE", RoomConfig(bot_levels=levels, **cfg), host)
    socks = [Sock() for _ in range(people)]
    for i, s in enumerate(socks):
        room.join(HOST if i == 0 else f"u{i}", f"P{i}", i)
        await room.connect(i, s, room.nonce(i))
    room.status, room.match = "GAME_END", new_match()
    return room, socks


def test_everyone_accepts_and_the_same_table_starts_by_itself():
    async def run() -> None:
        mgr = RoomManager()
        old, socks = await finished(mgr, 2, time_limit=15, base_points=300, rounds=2, tutor=True)
        nxt, seat = await old.accept_rematch(mgr, 1, old.nonce(1))
        assert (seat, nxt.host_id) == (1, "u1")
        state = socks[0].last("REMATCH")
        assert state == {"room_id": nxt.id, "accepted": [1], "waiting": [0], "started": False}
        first = Sock()
        await nxt.connect(1, first, nxt.nonce(1))
        assert nxt.status == "WAITING"  # the other one has not decided
        same, seat = await old.accept_rematch(mgr, 0, old.nonce(0))
        assert same is nxt and seat == 0 and nxt.host_id == HOST  # the host keeps the table
        assert nxt.status == "WAITING"
        await nxt.connect(0, Sock(), nxt.nonce(0))
        assert nxt.status == "IN_GAME"
        assert "PLAYER_DISCONNECTED" not in first.kinds()
        assert [s.name for s in nxt.seats if s] == [s.name for s in old.seats if s]
        a, b = old.config, nxt.config
        assert a == b and a is not b and a.bot_levels is not b.bot_levels
        assert socks[0].last("REMATCH")["started"] is True
        assert nxt.rematch_of is None
        await mgr.shutdown()

    asyncio.run(run())


def test_two_presses_at_once_land_at_one_table():
    async def run() -> None:
        mgr = RoomManager()
        old, _ = await finished(mgr, 4)
        got = await asyncio.gather(*(old.accept_rematch(mgr, i % 4, old.nonce(i % 4))
                                     for i in range(8)))
        assert len({r.id for r, _ in got}) == 1 and len(mgr.rooms) == 2
        assert [s for _, s in got] == [0, 1, 2, 3] * 2  # a second press keeps the seat
        await mgr.shutdown()

    asyncio.run(run())


def test_someone_who_leaves_no_longer_holds_up_the_table():
    async def run() -> None:
        mgr = RoomManager()
        old, socks = await finished(mgr, 2)
        nxt, _ = await old.accept_rematch(mgr, 0, old.nonce(0))
        await nxt.connect(0, Sock(), nxt.nonce(0))
        assert nxt.seats[1] is None and nxt.status == "WAITING"  # their seat stays open
        await old.disconnect(1, socks[1])
        assert nxt.status == "WAITING"  # perhaps only a reload
        await asyncio.sleep(0.1)
        assert nxt.status == "IN_GAME" and nxt.seats[1].is_bot
        with pytest.raises(ValueError, match="already started"):
            await old.accept_rematch(mgr, 1, old.nonce(1))
        late = Sock()  # they come back to the old result: it says the table is playing
        await old.connect(1, late, old.nonce(1))
        assert late.last("REMATCH")["started"] is True
        await mgr.shutdown()

    asyncio.run(run())


def test_a_reload_of_the_result_page_keeps_the_choice():
    async def run() -> None:
        mgr = RoomManager()
        old, socks = await finished(mgr, 2)
        nxt, _ = await old.accept_rematch(mgr, 0, old.nonce(0))
        await nxt.connect(0, Sock(), nxt.nonce(0))
        await old.disconnect(1, socks[1])
        await old.connect(1, Sock(), old.nonce(1))
        await asyncio.sleep(0.1)
        assert nxt.status == "WAITING"
        await mgr.shutdown()

    asyncio.run(run())


def test_a_player_without_an_account_gets_one_seat_and_takes_another_if_theirs_is_gone():
    async def run() -> None:
        mgr = RoomManager()
        room = mgr.create("old", "PRIVATE", RoomConfig(bot_levels=[None, None, None, 2]), None)
        for i in range(3):
            room.join(None, f"P{i}", i)
            await room.connect(i, Sock(), room.nonce(i))
        room.status = "GAME_END"
        nxt, seat = await room.accept_rematch(mgr, 0, room.nonce(0))
        assert (await room.accept_rematch(mgr, 0, room.nonce(0)))[1] == seat == 0
        assert nxt.host_id is None  # anyone at the table may start, as before
        nxt.join(None, "stranger", 1)
        assert (await room.accept_rematch(mgr, 1, room.nonce(1)))[1] == 2
        with pytest.raises(ValueError, match="room full"):
            await room.accept_rematch(mgr, 2, room.nonce(2))
        await mgr.shutdown()

    asyncio.run(run())


def test_only_people_of_a_finished_private_table_can_ask():
    async def run() -> None:
        mgr = RoomManager()
        old, _ = await finished(mgr, 1)
        for seat, nonce in ((0, "wrong"), (1, old.nonce(1)), (1, "")):
            with pytest.raises(NotSeated):
                await old.accept_rematch(mgr, seat, nonce)
        for kind, status in (("PRIVATE", "IN_GAME"), ("QUICK", "GAME_END"),
                             ("PRACTICE", "GAME_END")):
            old.kind, old.status = kind, status
            with pytest.raises(ValueError, match="no rematch"):
                await old.accept_rematch(mgr, 0, old.nonce(0))
        assert old.rematch is None
        await mgr.shutdown()

    asyncio.run(run())


def test_nobody_hears_anyone_elses_ticket():
    async def run() -> None:
        mgr = RoomManager()
        old, socks = await finished(mgr, 3)
        watcher = Sock()
        await old.connect(None, watcher)
        nxt, _ = await old.accept_rematch(mgr, 0, old.nonce(0))
        await old.accept_rematch(mgr, 1, old.nonce(1))
        heard = json.dumps([s.got for s in (*socks, watcher)])
        assert nxt.nonce(0) not in heard and nxt.nonce(1) not in heard and "token" not in heard
        assert "REMATCH" not in watcher.kinds()  # a seat may be open: the id is for players
        again = Sock()
        await old.connect(None, again)
        assert "REMATCH" not in again.kinds()
        await mgr.shutdown()

    asyncio.run(run())


def test_rematch_over_http(client):
    room = create(client, [None, 1, 1, 1])
    base = f"/api/v1/rooms/{room['room_id']}"
    j = client.post(f"{base}/join", json={"name": "me"}).json()
    ask = {"ws_token": j["ws_token"]}
    assert client.post(f"{base}/rematch", json=ask).status_code == 409  # not over yet
    with client.websocket_connect(f"/ws/game/{room['room_id']}?token={j['ws_token']}") as ws:
        client.post(f"{base}/start")
        play_until_game_end(ws, 0, [])
        r = client.post(f"{base}/rematch", json=ask)
        assert r.status_code == 200, r.text
    new = r.json()
    claims = decode_token(new["ws_token"], "ws")
    assert claims["room"] == new["room"]["room_id"] != room["room_id"] and claims["seat"] == 0
    assert new["room"]["config"] == {**room["room"]["config"]}
    with client.websocket_connect(
            f"/ws/game/{new['room']['room_id']}?token={new['ws_token']}") as ws:
        play_until_game_end(ws, 0, [])  # alone with bots it starts on arrival
    bad = create_ws_token(room["room_id"], 0, None, "x", "nope")
    assert client.post(f"{base}/rematch", json={"ws_token": bad}).status_code == 403
    assert client.post(f"{base}/rematch", json={"ws_token": "junk"}).status_code == 401
    client.app.state.rooms.rooms.pop(room["room_id"])  # swept ten minutes later
    assert client.post(f"{base}/rematch", json=ask).status_code == 404


def test_a_real_match_ends_with_a_rematch_state_for_whoever_reconnects():
    async def run() -> None:
        mgr = RoomManager()
        cfg = RoomConfig(time_limit=None, bot_levels=[None, 1, 1, 1], bot_delay=0,
                         next_hand_delay=0)
        room = mgr.create("r", "PRIVATE", cfg, None)
        room.join(None, "A")
        room.seats[0].taken_over, room.seats[0].agent = True, room.seats[1].agent
        await room.start()
        await until(room, "GAME_END")
        nxt, _ = await room.accept_rematch(mgr, 0, room.nonce(0))
        late = Sock()
        await room.connect(0, late, room.nonce(0))
        assert late.kinds().index("GAME_END") < late.kinds().index("REMATCH")
        assert nxt.seats[1].bot_level == 1 and nxt.seats[1].agent is not room.seats[1].agent
        await mgr.shutdown()

    asyncio.run(run())
