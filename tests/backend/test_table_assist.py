"""Table helpers: the match record in the room state and quick phrases."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

from backend.ws import hub
from backend.ws.hub import PHRASES, Room, RoomConfig, RoomManager
from tests.backend.test_result_resync import Sock, until
from tests.backend.test_rooms_ws import create, play_until_game_end


def table(**kw) -> Room:
    cfg = RoomConfig(time_limit=None, bot_levels=[None, None, 2, 2], bot_delay=30, **kw)
    room = RoomManager().create("r", "PRIVATE", cfg, None)
    room.join(None, "A")
    room.join(None, "B")
    return room


def test_match_record_adds_up_and_survives_a_reload(client):
    room = create(client, [None, 2, 2, 2])
    j = client.post(f"/api/v1/rooms/{room['room_id']}/join", json={}).json()
    url = f"/ws/game/{room['room_id']}?token={j['ws_token']}"
    with client.websocket_connect(url) as ws:
        assert client.post(f"/api/v1/rooms/{room['room_id']}/start").status_code == 200
        end = play_until_game_end(ws, j["seat"], [])
    with client.websocket_connect(url) as ws:
        joined = ws.receive_json()
        assert joined["type"] == "JOINED"
    match = joined["payload"]["room"]["match"]
    rows = match["history"]
    assert len(rows) == match["hands_played"] >= 4
    assert [sum(r["payments"][p] for r in rows) for p in range(4)] == end["final_scores"]
    for r in rows:
        assert set(r) == {"dealer", "streak", "round_wind", "winner", "loser", "self_draw",
                          "flower_win", "tai", "items", "payments"}  # no hands in here
        if r["winner"] is None:
            assert r["payments"] == [0, 0, 0, 0] and r["tai"] == 0 and r["items"] == []
            continue
        assert r["payments"][r["winner"]] > 0
        if r["loser"] is not None:
            assert not r["self_draw"] and r["payments"][r["loser"]] < 0
        if not r["flower_win"]:  # whoever paid most paid for every tai shown
            assert -min(r["payments"]) == 100 + 50 * r["tai"]


def test_match_record_survives_a_restart():
    async def run() -> None:
        cfg = RoomConfig(time_limit=None, bot_levels=[2, 2, 2, 2], bot_delay=0, next_hand_delay=9)
        room = RoomManager().create("r", "PRIVATE", cfg, None)
        await room.start()
        await until(room, "ROUND_END")
        snap = json.loads(json.dumps(room.snapshot()))
        again = RoomManager().create("r", "PRIVATE", cfg, None)
        again.restore(snap)
        assert again.public()["match"]["history"] == room.public()["match"]["history"] != []
        await room.close()

    asyncio.run(run())


def test_a_phrase_reaches_everyone_with_its_id_and_is_rate_limited(monkeypatch):
    async def run() -> None:
        room = table()
        a, b, watcher = Sock(), Sock(), Sock()
        await room.connect(0, a, room.nonce(0))
        await room.connect(1, b, room.nonce(1))
        await room.connect(None, watcher)

        async def say(seat: int, phrase: object) -> None:
            await room.handle(seat, {"type": "PHRASE", "payload": {"id": phrase}})

        await say(0, "nice")
        for sock in (a, b, watcher):
            assert sock.last("CHAT") == {"seat": 0, "message": "打得好", "phrase": "nice"}
        await say(0, "thanks")  # too soon
        assert a.last("ERROR")["code"] == "PHRASE_COOLDOWN"
        assert b.kinds().count("CHAT") == 1 and "ERROR" not in b.kinds()
        await say(1, "hello")  # the limit is per player
        assert a.last("CHAT")["seat"] == 1
        monkeypatch.setattr(hub, "PHRASE_COOLDOWN", 0)
        for bad in ("nope", None, 3, ["nice"], {"a": 1}):
            await say(0, bad)
            assert a.last("ERROR")["code"] == "UNKNOWN_PHRASE"
        assert b.kinds().count("CHAT") == 2
        await say(0, "thanks")
        assert b.last("CHAT")["phrase"] == "thanks"
        await room.close()

    asyncio.run(run())


def test_clients_know_the_same_phrases():
    source = (Path(__file__).parents[2] / "frontend/content/phrases.ts").read_text("utf-8")
    assert dict(re.findall(r'\{ id: "(\w+)", text: "([^"]+)" \}', source)) == PHRASES


def test_clients_can_tell_a_guided_game():
    assert table(tutor=True).public()["config"]["tutor"] is True
    assert table().public()["config"]["tutor"] is False
