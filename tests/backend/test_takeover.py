import asyncio
import time

import pytest

from tests.backend.test_rooms_ws import create


def test_disconnect_takeover_and_reconnect(client, monkeypatch):
    from backend import config

    monkeypatch.setenv("GRACE_PERIOD_SEC", "0.2")
    config.get_settings.cache_clear()
    room = create(client, [None, 3, 3, 3], time_limit=None, bot_delay=0.05)
    j = client.post(f"/api/v1/rooms/{room['room_id']}/join", json={"name": "me"}).json()
    url = f"/ws/game/{room['room_id']}?token={j['ws_token']}"
    with client.websocket_connect(url) as ws:
        ws.receive_json()
        assert client.post(f"/api/v1/rooms/{room['room_id']}/start").status_code == 200
        while ws.receive_json()["type"] != "STATE_UPDATE":
            pass
    # socket closed mid-game: after the grace period a bot plays this seat
    deadline = time.time() + 5
    seat = None
    while time.time() < deadline:
        seat = client.get(f"/api/v1/rooms/{room['code']}").json()["seats"][j["seat"]]
        if seat["taken_over"]:
            break
        time.sleep(0.1)
    assert seat and seat["taken_over"]
    # the hand keeps going without us
    time.sleep(0.5)
    info = client.get(f"/api/v1/rooms/{room['code']}").json()
    assert info["status"] in ("IN_GAME", "ROUND_END", "GAME_END")
    # reconnecting within the window gives the seat back
    with client.websocket_connect(url) as ws:
        assert ws.receive_json()["type"] == "JOINED"
        seat = client.get(f"/api/v1/rooms/{room['code']}").json()["seats"][j["seat"]]
        assert not seat["taken_over"]


def test_others_learn_how_long_until_the_ai_takes_over(client, monkeypatch):
    from backend import config

    monkeypatch.setenv("GRACE_PERIOD_SEC", "30")
    config.get_settings.cache_clear()
    room = create(client, [None, None, 3, 3], time_limit=None)
    a = client.post(f"/api/v1/rooms/{room['room_id']}/join", json={"name": "A"}).json()
    b = client.post(f"/api/v1/rooms/{room['room_id']}/join", json={"name": "B"}).json()
    base = f"/ws/game/{room['room_id']}?token="
    with client.websocket_connect(base + a["ws_token"]) as wa:
        wa.receive_json()
        with client.websocket_connect(base + b["ws_token"]) as wb:
            wb.receive_json()
            assert client.post(f"/api/v1/rooms/{room['room_id']}/start").status_code == 200
            while wb.receive_json()["type"] != "STATE_UPDATE":
                pass
        # B left mid-game: A hears it, with the grace period to show a countdown
        while (msg := wa.receive_json())["type"] != "PLAYER_DISCONNECTED":
            pass
        assert msg["payload"] == {"seat": b["seat"], "grace": 30.0}


def _start_without(client, connect_b: bool, monkeypatch, grace: str):
    """A stays; B takes a seat and (optionally) opens the table, then leaves before the start."""
    from backend import config

    monkeypatch.setenv("GRACE_PERIOD_SEC", grace)
    config.get_settings.cache_clear()
    room = create(client, [None, None, 3, 3], time_limit=None, bot_delay=0)
    base = f"/api/v1/rooms/{room['room_id']}"
    a = client.post(f"{base}/join", json={"name": "A"}).json()
    b = client.post(f"{base}/join", json={"name": "B"}).json()
    ws_url = f"/ws/game/{room['room_id']}?token="
    if connect_b:
        with client.websocket_connect(ws_url + b["ws_token"]) as wb:
            wb.receive_json()
    return base, ws_url, a, b


@pytest.mark.parametrize("connect_b", [True, False])
def test_a_seat_nobody_is_at_when_the_match_starts_is_taken_over(client, monkeypatch, connect_b):
    base, ws_url, a, b = _start_without(client, connect_b, monkeypatch, "0.2")
    with client.websocket_connect(ws_url + a["ws_token"]) as wa:
        wa.receive_json()
        assert client.post(f"{base}/start").status_code == 200
        away = None
        while (msg := wa.receive_json())["type"] != "SEAT_BOT_FILL":
            if msg["type"] == "PLAYER_DISCONNECTED" and msg["payload"]["grace"] is not None:
                away = msg["payload"]
        assert away == {"seat": b["seat"], "grace": 0.2}
        assert msg["payload"]["seat"] == b["seat"]


def test_arriving_in_time_after_the_start_keeps_the_seat(client, monkeypatch):
    base, ws_url, a, b = _start_without(client, True, monkeypatch, "0.6")
    with client.websocket_connect(ws_url + a["ws_token"]) as wa:
        wa.receive_json()
        client.post(f"{base}/start")
        with client.websocket_connect(ws_url + b["ws_token"]) as wb:
            wb.receive_json()
            time.sleep(1)
            seat = client.get(base).json()["seats"][b["seat"]]
            assert seat["connected"] and not seat["taken_over"]


def test_leaving_between_two_hands_is_taken_over_too(monkeypatch):
    from backend import config
    from backend.ws.hub import RoomConfig, RoomManager

    monkeypatch.setenv("GRACE_PERIOD_SEC", "0.1")
    config.get_settings.cache_clear()

    async def run() -> None:
        cfg = RoomConfig(time_limit=None, bot_levels=[None, 2, 2, 2], next_hand_delay=30)
        room = RoomManager().create("r", "PRIVATE", cfg, None)
        seat = room.join(None, "A")
        ws = Recorder()
        await room.connect(seat, ws, room.nonce(seat))
        room.status = "ROUND_END"
        await room.disconnect(seat, ws)
        await asyncio.sleep(0.3)
        assert room.seats[seat].taken_over
        await room.close()

    asyncio.run(run())
    config.get_settings.cache_clear()


class Recorder:
    def __init__(self) -> None:
        self.got: list[dict] = []

    async def send_json(self, data: dict) -> None:
        self.got.append(data)
