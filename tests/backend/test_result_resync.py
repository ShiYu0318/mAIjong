"""Connecting while a hand's result is up: the server repeats how the hand ended."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from backend.ws.hub import Room, RoomConfig, RoomManager
from tests.backend.test_rooms_ws import create, play_until_game_end


class Sock:
    def __init__(self) -> None:
        self.got: list[dict[str, Any]] = []

    async def send_json(self, data: dict[str, Any]) -> None:
        self.got.append(data)

    def kinds(self) -> list[str]:
        return [m["type"] for m in self.got]

    def last(self, kind: str) -> dict[str, Any]:
        return next(m["payload"] for m in reversed(self.got) if m["type"] == kind)


async def until(room: Room, status: str) -> None:
    for _ in range(3000):
        if room.status == status and not room.lock.locked():
            return
        await asyncio.sleep(0.01)
    raise AssertionError(f"never reached {status}")


def test_result_and_countdown_are_repeated_between_hands():
    async def run() -> None:
        saved: list[str] = []
        cfg = RoomConfig(time_limit=None, bot_levels=[None, 2, 2, 2], bot_delay=0,
                         next_hand_delay=5)
        room = RoomManager(save_hook=lambda r, g, *_: saved.append(g.game_id),
                           progress_hook=lambda *_: {0: [{"type": "XP", "xp": 5}]},
                           ).create("r", "PRIVATE", cfg, None)
        seat = room.join(None, "A")
        live = Sock()
        await room.connect(seat, live, room.nonce(seat))
        room.seats[seat].taken_over = True  # let an AI play it: only the ending matters
        room.seats[seat].agent = room.seats[1].agent
        await room.start()
        await until(room, "ROUND_END")
        assert room.game is not None and room.match is not None and room.match.hands_played == 1
        end = "WIN_DECLARED" if room.game.result["kind"] == "HU" else "ROUND_DRAW"
        assert live.last(end)["game_id"] == room.game.game_id

        await asyncio.sleep(0.3)
        for who in (seat, None):  # the player reloads; a spectator arrives
            late = Sock()
            await room.connect(who, late, room.nonce(seat))
            assert late.last(end) == live.last(end)
            assert late.last("STATE_UPDATE")["hand_no"] == 1  # not the next hand's number
            assert late.last("HAND_SAVED") == {"game_id": saved[0]}
            assert 0 < late.last("NEXT_HAND_IN")["seconds"] <= 4.75  # what is left of 5
            assert "PROGRESS" not in late.kinds() and "GAME_END" not in late.kinds()

        await room.close()

    asyncio.run(run())


def test_final_ranking_is_repeated_after_the_match(client):
    room = create(client, [None, 2, 2, 2])
    j = client.post(f"/api/v1/rooms/{room['room_id']}/join", json={}).json()
    url = f"/ws/game/{room['room_id']}?token={j['ws_token']}"
    with client.websocket_connect(url) as ws:
        client.post(f"/api/v1/rooms/{room['room_id']}/start")
        end = play_until_game_end(ws, j["seat"], [])
    with client.websocket_connect(url) as ws:
        got = {}
        while "GAME_END" not in got:
            msg = ws.receive_json()
            got[msg["type"]] = msg["payload"]
    assert got["GAME_END"] == end
    assert "WIN_DECLARED" in got or "ROUND_DRAW" in got
    assert got["HAND_SAVED"]["game_id"] == got["STATE_UPDATE"]["game_id"]
    assert "NEXT_HAND_IN" not in got


def test_a_live_hand_repeats_no_old_result():
    async def run() -> None:
        cfg = RoomConfig(time_limit=None, bot_levels=[None, 2, 2, 2], bot_delay=30,
                         next_hand_delay=0)
        room = RoomManager().create("r", "PRIVATE", cfg, None)
        seat = room.join(None, "A")
        await room.connect(seat, Sock(), room.nonce(seat))
        await room.start()
        room.hand_end, room.status = ("ROUND_DRAW", {"game_id": "x"}), "ROUND_END"
        room._schedule_next_hand()
        await asyncio.sleep(0.1)
        late = Sock()
        await room.connect(seat, late, room.nonce(seat))
        assert room.status == "IN_GAME"
        assert not {"ROUND_DRAW", "WIN_DECLARED", "NEXT_HAND_IN"} & set(late.kinds())
        await room.close()

    asyncio.run(run())


def test_restart_between_two_hands_has_no_result_but_still_syncs():
    fakeredis = pytest.importorskip("fakeredis")
    from tests.backend.test_redis_store import make_store

    async def run() -> None:
        server = fakeredis.FakeServer()
        cfg = RoomConfig(time_limit=None, bot_levels=[None, 2, 2, 2], bot_delay=0,
                         next_hand_delay=5)
        first = RoomManager(store=make_store(server))
        room = first.create("r", "PRIVATE", cfg, None)
        seat = room.join(None, "A")
        await room.start()
        room.seats[seat].taken_over = True
        room.seats[seat].agent = room.seats[1].agent
        async with room.lock:
            room._schedule_actors()
        await until(room, "ROUND_END")
        await asyncio.sleep(0.05)
        await first.shutdown()

        second = RoomManager(store=make_store(server))
        assert await second.restore() == 1
        back = second.get("r")
        assert back is not None and back.status == "ROUND_END" and back.game is None
        late = Sock()
        await back.connect(seat, late, back.nonce(seat))
        assert late.kinds()[-1] == "NEXT_HAND_IN" and 0 < late.last("NEXT_HAND_IN")["seconds"] <= 5
        await second.shutdown()

    asyncio.run(run())
