"""Watching a table: what a spectator is sent, and what must never reach one."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import pytest
from starlette.websockets import WebSocketDisconnect

from backend.ws.hub import RoomConfig, RoomManager
from engine.actions import ActionType
from engine.game import acting_players, get_legal_actions
from tests.backend.test_result_resync import Sock
from tests.backend.test_rooms_ws import create

# everything a spectator may hear; a new message type has to be added here on purpose
PUBLIC = {"ROOM_STATE", "SPECTATORS", "GAME_START", "NEXT_ROUND", "STATE_UPDATE", "PLAYER_ACTION",
          "WIN_DECLARED", "ROUND_DRAW", "HAND_SAVED", "NEXT_HAND_IN", "GAME_END", "CHAT",
          "PLAYER_DISCONNECTED", "PLAYER_RECONNECTED", "SEAT_BOT_FILL"}


def check_nothing_private(messages: list[dict[str, Any]]) -> None:
    assert {m["type"] for m in messages} <= PUBLIC
    for m in messages:
        p = m["payload"]
        if m["type"] == "STATE_UPDATE" and p["phase"] != "ENDED":
            assert p["you"] is None and p["last_draw"] is None and p["result"] is None
            for pl in p["players"]:
                assert pl["hand"] is None and "waits" not in pl
                for meld in pl["melds"]:
                    if meld["type"] == "AN_KONG":
                        assert meld["tiles"] == [None] * 4 and meld["called"] is None
        elif m["type"] == "PLAYER_ACTION":
            ev = p["event"]
            assert ev["type"] not in ("DEAL", "HU")
            if ev.get("private") or ev.get("kind") == "AN_KONG":
                assert ev["tile"] is None and ev["action_id"] is None


def test_a_spectator_of_a_whole_match_sees_no_hidden_tile():
    async def run() -> None:
        mgr = RoomManager(save_hook=lambda *_: None,
                          progress_hook=lambda *_: {0: [{"type": "XP", "xp": 5}]})
        cfg = RoomConfig(time_limit=None, bot_levels=[None, 3, 3, 3], bot_delay=0,
                         next_hand_delay=0, tutor=True)
        room = mgr.create("r", "PRIVATE", cfg, None)
        me, watcher = Sock(), Sock()
        await room.connect(None, watcher)
        await room.connect(room.join(None, "A"), me, room.nonce(0))
        await room.start()
        # by the clock: hands are saved in threads, so the turns of this loop a match takes
        # depend on how busy the machine is
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            await asyncio.sleep(0)
            if room.status == "GAME_END" and not room.lock.locked():
                break
            g = room.game
            if room.status != "IN_GAME" or room.lock.locked() or 0 not in acting_players(g):
                continue
            legal = get_legal_actions(g, 0)
            if any(a.type is ActionType.DISCARD for a in legal):
                await room.handle(0, {"type": "HINT_REQUEST"})
            # a concealed kong whenever there is one, then whatever ends hands soonest
            pick = next((a for kind in (ActionType.HU, ActionType.KONG, ActionType.PASS)
                         for a in legal if a.type is kind), None)
            if pick is None:
                pick = room.seats[1].agent.act(g, 0, legal)
            await room.handle(0, {"type": "ACTION", "payload": pick.to_dict()})
        assert room.status == "GAME_END"
        assert {"DEAL", "HINT_RESULT", "TUTOR_NOTE", "PROGRESS",
                "ACTION_REQUEST"} <= set(me.kinds())
        assert {"STATE_UPDATE", "PLAYER_ACTION", "GAME_END"} <= set(watcher.kinds())
        check_nothing_private(watcher.got)
        late = Sock()
        await room.connect(None, late)
        check_nothing_private(late.got)
        assert "GAME_END" in late.kinds()
        await mgr.shutdown()

    asyncio.run(run())


def test_everyone_is_told_how_many_are_watching():
    async def run() -> None:
        room = RoomManager().create("r", "PRIVATE", RoomConfig(), None)
        me, one, two = Sock(), Sock(), Sock()
        await room.connect(room.join(None, "A"), me, room.nonce(0))
        await room.connect(None, one)
        await room.connect(None, two)
        assert me.last("SPECTATORS") == one.last("SPECTATORS") == {"count": 2}
        assert two.last("ROOM_STATE")["spectators"] == 2
        await room.disconnect(None, one)
        await room.disconnect(None, one)  # late goodbye: counted once
        assert me.last("SPECTATORS") == {"count": 1}

    asyncio.run(run())


def test_a_spectator_can_neither_chat_nor_act(client):
    room = create(client, [None, 1, 1, 1])
    base = f"/api/v1/rooms/{room['room_id']}"
    j = client.post(f"{base}/join", json={"name": "me"}).json()
    url = f"/ws/game/{room['room_id']}"
    with client.websocket_connect(f"{url}?token={j['ws_token']}") as me, \
            client.websocket_connect(url) as watcher:
        for kind in ("CHAT", "ACTION", "HINT_REQUEST", "EXTEND_TIME", "READY"):
            watcher.send_json({"type": kind, "payload": {"message": "psst"}})
        me.send_json({"type": "CHAT", "payload": {"message": "hello"}})
        while (msg := me.receive_json())["type"] != "CHAT":
            assert msg["type"] != "ERROR"
        assert msg["payload"]["message"] == "hello"


def test_practice_cannot_be_watched(client):
    sc = client.get("/api/v1/practice/scenarios").json()
    if not sc:
        pytest.skip("no scenarios")
    played = client.post(f"/api/v1/practice/scenarios/{sc[0]['id']}/play").json()
    room_id = played["room"]["room_id"]
    with client.websocket_connect(f"/ws/game/{room_id}") as ws, \
            pytest.raises(WebSocketDisconnect) as e:
        ws.receive_json()
    assert e.value.code == 4403
