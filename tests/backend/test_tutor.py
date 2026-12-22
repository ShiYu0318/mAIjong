from engine import tiles
from tests.backend.conftest import auth, register
from tests.backend.test_rooms_ws import create

P = tiles.parse


def test_analyze_tenpai_and_discards(client):
    r = client.post("/api/v1/tutor/analyze", json={"hand": P("123m 456m 789m 111p 57s 東東")})
    assert r.status_code == 200
    body = r.json()
    assert body["shanten"] == 0 and [w["name"] for w in body["waits"]] == ["6條"]
    assert body["waits"][0]["tai"] == 2  # 門清 + 中洞
    r = client.post("/api/v1/tutor/analyze", json={"hand": P("123m 456m 789m 111p 57s 東東 北")})
    assert r.json()["discards"][0]["name"] == "北"
    r = client.post("/api/v1/tutor/analyze", json={"hand": P("123m")})
    assert r.status_code == 422


def test_quiz_round_trip_and_progress(client):
    token, _ = register(client)
    q = client.get("/api/v1/tutor/quiz?difficulty=1").json()
    hand = q["position"]["hand"]
    r = client.post("/api/v1/tutor/quiz/answer", headers=auth(token),
                    json={"quiz_token": q["quiz_token"], "tile": hand[0]})
    assert r.status_code == 200
    body = r.json()
    assert body["verdict"] in ("best", "good", "worse") and body["explanation"]
    prog = client.get("/api/v1/tutor/progress", headers=auth(token)).json()
    assert any(p["lesson_id"] == "quiz" for p in prog)
    r = client.put("/api/v1/tutor/progress/tiles", headers=auth(token),
                   json={"status": "COMPLETED", "quiz_score": 1})
    assert r.status_code == 200 and r.json()["status"] == "COMPLETED"
    assert client.post("/api/v1/tutor/quiz/answer",
                       json={"quiz_token": "bad", "tile": 0}).status_code == 400
    assert len(client.get("/api/v1/tutor/lessons").json()) == 8


def test_guided_game_sends_coach_notes(client):
    room = create(client, [None, 1, 1, 1], tutor=True)
    j = client.post(f"/api/v1/rooms/{room['room_id']}/join", json={}).json()
    with client.websocket_connect(f"/ws/game/{room['room_id']}?token={j['ws_token']}") as ws:
        ws.receive_json()
        client.post(f"/api/v1/rooms/{room['room_id']}/start")
        notes = []
        for _ in range(400):
            msg = ws.receive_json()
            if msg["type"] == "TUTOR_NOTE":
                notes.append(msg["payload"])
                if len(notes) >= 2:
                    break
            if msg["type"] == "ACTION_REQUEST" and msg["payload"]["player"] == j["seat"]:
                legal = msg["payload"]["legal_actions"]
                pick = next((a for a in legal if a["action_type"] == "PASS"), legal[0])
                ws.send_json({"type": "ACTION", "payload": pick})
    assert len(notes) >= 2 and all(n["text"] for n in notes)
    # enough structure for the client to word the note in English
    assert all(n["chosen"]["tile"] == n["tile"] and n["who"] and isinstance(n["human"], bool)
               for n in notes)


def test_analyze_refuses_impossible_tiles(client):
    """#10: melds that cannot exist are explained instead of analysed."""
    hand = P("123m 456m 789m 11p 57s")  # 13 tiles with one meld
    hand = [*hand, *P("東")]

    def post(melds, flowers=()):
        return client.post("/api/v1/tutor/analyze",
                           json={"hand": hand, "melds": melds, "flowers": list(flowers)})

    for tiles_, kind, text in (
        ([99, 99, 99], "PON", "編號"), ([-1, -1, -1], "PON", "編號"), ([34, 34, 34], "PON", "編號"),
        ([30, 30, 31], "PON", "相同"), ([5, 5, 5, 5], "PON", "張數"),
        ([5, 5, 5], "AN_KONG", "張數"),
        ([8, 9, 10], "CHI", "同花色"), ([27, 28, 29], "CHI", "同花色"),
        ([25, 26, 27], "CHI", "同花色"),
        ([1, 3, 5], "CHI", "同花色"), ([18, 18, 18], "PON", "最多 4 張"),
    ):
        r = post([{"type": kind, "tiles": tiles_}])
        assert r.status_code == 422 and text in r.json()["detail"], (tiles_, kind, r.text)
    assert "重複" in post([], [34, 34]).json()["detail"]
    ok = post([{"type": "CHI", "tiles": [21, 19, 20]}])
    assert ok.status_code == 200 and ok.json()["shanten"] >= 0


def test_analyze_counts_tiles_already_in_melds(client):
    # waiting on 6條 with three of them in an exposed pung: only one is left
    r = client.post("/api/v1/tutor/analyze", json={
        "hand": P("123m 456m 789m 57s 東東"), "melds": [{"type": "PON", "tiles": P("666s")}]})
    assert r.status_code == 200 and r.json()["uke_ire"] == P("6s") and r.json()["uke_count"] == 1


def test_quiz_view_keeps_opponents_concealed_kongs_hidden():
    """#15: the view carries every seat's melds, but not what a concealed kong is made of."""
    from ai.explainability.analysis import QuizPosition, quiz_view
    from engine.game import new_game
    from engine.hand import Meld, MeldType

    s = new_game(seed=1)
    kong = Meld(MeldType.AN_KONG, (5, 5, 5, 5))
    pon = Meld(MeldType.PON, (7, 7, 7), 7, 2)
    s.melds[0], s.melds[1] = [kong], [kong, pon]
    view = quiz_view(QuizPosition(1, 0, 0, s))
    assert view["melds"][0]["tiles"] == [5] * 4 == view["opponent_melds"][0][0]["tiles"]
    hidden, shown = view["opponent_melds"][1]
    assert hidden["type"] == "AN_KONG" and hidden["tiles"] == [None] * 4
    assert shown["tiles"] == [7, 7, 7] and view["opponent_melds"][2:] == [[], []]


def test_every_tile_of_a_quiz_hand_can_be_answered():
    """A hand that has just called may not discard some of its tiles: never a question."""
    import random

    from ai.explainability.analysis import generate_quiz
    from engine.actions import ActionType
    from engine.game import get_legal_actions

    for seed in range(12):
        q = generate_quiz(random.Random(seed), 1 + seed % 3)
        legal = {a.tile for a in get_legal_actions(q.state, q.seat)
                 if a.type is ActionType.DISCARD}
        assert legal == set(q.state.hands[q.seat])
