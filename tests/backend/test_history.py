"""Profile statistics and match history from the per-player hand table."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, select

from backend import db as dbmod
from backend.history import backfill
from backend.models import Game, GamePlayer, Room, User, now
from tests.backend.conftest import auth, register
from tests.backend.test_rooms_ws import create, play_until_game_end


def _hu(winner: int, loser: int | None, tai: int, payments: list[int], final: list[int],
        **kw: Any) -> dict[str, Any]:
    return {"kind": "HU", "winner": winner, "loser": loser, "self_draw": loser is None,
            "tai_breakdown": [{"id": "T05", "name": "門清", "tai": tai}], "dealer_tai": 0,
            "tai": tai, "payments": payments, "final_scores": final, "flower_win": None, **kw}


def _seats(user: str, dealer: int, taken_over: bool = False) -> list[dict[str, Any]]:
    return [{"seat": i, "name": "me" if i == 0 else f"bot{i}", "is_bot": i != 0,
             "user_id": user if i == 0 else None, "taken_over": taken_over and i == 0,
             "seat_wind": (i - dealer) % 4} for i in range(4)]


def _old_match(user: str, taken_over: bool = False) -> None:
    """One round as an older version stored it: dealers 2, 3, 0, 1, no player rows."""
    hands = [
        _hu(0, None, 3, [750, -250, -250, -250], [750, -250, -250, -250]),
        _hu(1, 0, 2, [-200, 200, 0, 0], [550, -50, -250, -250]),
        _hu(2, 0, 0, [-100, 0, 100, 0], [450, -50, -150, -250], flower_win="ROB_HELD_SEVEN"),
        _hu(3, 2, 1, [0, 0, -150, 150], [450, -50, -300, -100]),
    ]
    with dbmod.session_factory()() as db:
        room = Room(type="PRIVATE", config={"rounds": 1})
        db.add(room)
        db.flush()
        start = now()
        for i, r in enumerate(hands):
            db.add(Game(room_id=room.id, round_wind=0, dealer_seq=i, seats=_seats(
                user, (2 + i) % 4, taken_over), result=r, created_at=start + timedelta(minutes=i)))
        db.commit()


def test_stats_and_history_from_older_hands(client):
    token, user = register(client)
    _old_match(user["id"])
    with dbmod.get_engine().begin() as conn:
        assert backfill(conn) == 4
    s = client.get("/api/v1/profile/stats", headers=auth(token)).json()
    assert (s["hands"], s["wins"], s["self_draws"]) == (4, 1, 1)
    assert s["deal_ins"] == 1  # the robbed flower was not discarded
    assert (s["win_rate"], s["self_draw_share"], s["deal_in_rate"]) == (0.25, 1.0, 0.25)
    assert s["avg_tai"] == 3 and s["tai_types"] == [{"id": "T05", "name": "門清", "count": 1}]
    assert s["placements"] == [1, 0, 0, 0] and s["avg_placement"] == 1

    h = client.get("/api/v1/profile/history", headers=auth(token)).json()
    assert (h["total"], h["pages"]) == (1, 1)
    match = h["matches"][0]
    assert match["placement"] == 1 and match["score"] == 450
    assert match["opponents"] == ["bot1", "bot2", "bot3"]
    assert [x["outcome"] for x in match["hands"]] == ["self_draw", "deal_in", "other", "other"]
    assert [x["score_change"] for x in match["hands"]] == [750, -200, -100, 0]


def test_hands_a_bot_finished_are_listed_but_not_counted(client):
    token, user = register(client)
    _old_match(user["id"], taken_over=True)
    with dbmod.get_engine().begin() as conn:
        backfill(conn)
    s = client.get("/api/v1/profile/stats", headers=auth(token)).json()
    assert s["hands"] == 0 and s["win_rate"] is None and s["placements"] == [0] * 4
    h = client.get("/api/v1/profile/history", headers=auth(token)).json()
    assert all(x["taken_over"] for x in h["matches"][0]["hands"])


def test_a_played_match_is_recorded_as_it_ends(client):
    token, user = register(client)
    ends = []
    for _ in range(2):
        room = create(client, [None, 1, 3, 3], token)
        base = f"/api/v1/rooms/{room['room_id']}"
        j = client.post(f"{base}/join", json={}, headers=auth(token)).json()
        with client.websocket_connect(f"/ws/game/{room['room_id']}?token={j['ws_token']}") as ws:
            ws.receive_json()
            client.post(f"{base}/start", headers=auth(token))
            ends.append((room["room_id"], play_until_game_end(ws, j["seat"], [])))
    h = client.get("/api/v1/profile/history?limit=1", headers=auth(token)).json()
    assert (h["total"], h["pages"], len(h["matches"])) == (2, 2, 1)
    older = client.get("/api/v1/profile/history?limit=1&page=2", headers=auth(token)).json()
    for m, (room_id, end) in zip(older["matches"] + h["matches"], ends, strict=True):
        assert m["match_id"] == room_id
        assert m["placement"] == end["ranks"][m["seat"]]
        assert m["score"] == end["final_scores"][m["seat"]]
        assert sum(x["score_change"] for x in m["hands"]) == m["score"]
        assert [x["hand_index"] for x in m["hands"]] == list(range(len(m["hands"])))
    s = client.get("/api/v1/profile/stats", headers=auth(token)).json()
    assert s["matches"] == 2 and s["hands"] == len(
        client.get(f"/api/v1/users/{user['id']}/games?limit=100", headers=auth(token)).json())

    # the rows written live are the ones the backfill derives
    def rows() -> list[dict[str, Any]]:
        with dbmod.session_factory()() as db:
            return [{c.name: getattr(r, c.name) for c in GamePlayer.__table__.columns}
                    for r in db.scalars(select(GamePlayer).order_by(GamePlayer.game_id))]
    live = rows()
    with dbmod.get_engine().begin() as conn:
        conn.execute(delete(GamePlayer))
        backfill(conn)
    assert rows() == live


def test_history_is_empty_for_a_new_player_and_private(client):
    token, _ = register(client)
    assert client.get("/api/v1/profile/history", headers=auth(token)).json() == {
        "total": 0, "page": 1, "pages": 0, "matches": []}
    assert client.get("/api/v1/profile/stats").status_code == 401
    assert client.get("/api/v1/profile/history").status_code == 401


def test_a_local_database_from_before_the_table_is_filled_at_start(client):
    token, user = register(client)
    _old_match(user["id"])
    GamePlayer.__table__.drop(dbmod.get_engine())
    dbmod.init_db()
    dbmod.init_db()  # a second start adds nothing
    s = client.get("/api/v1/profile/stats", headers=auth(token)).json()
    assert s["hands"] == 4


def test_migration_creates_and_fills_the_table(tmp_path, monkeypatch):
    from backend import config

    url = f"sqlite:///{tmp_path / 'old.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    config.get_settings.cache_clear()
    dbmod.get_engine.cache_clear()
    dbmod.session_factory.cache_clear()
    try:
        cfg = Config()  # without the .ini, which would silence the loggers of later tests
        cfg.set_main_option("script_location", "backend/migrations")
        command.upgrade(cfg, "9c41e2b7d5a3")
        with dbmod.session_factory()() as db:
            user = User(username="old", email="old@example.com")
            db.add(user)
            db.commit()
            uid = user.id
        _old_match(uid)
        command.upgrade(cfg, "head")
        with dbmod.get_engine().connect() as conn:
            assert conn.scalar(sa.text("SELECT count(*) FROM game_players")) == 4
            index = sa.inspect(conn).get_indexes("game_players")
            assert [i["column_names"] for i in index] == [["user_id", "created_at"]]
        command.check(cfg)  # the models and the migrated schema agree
        command.downgrade(cfg, "9c41e2b7d5a3")
        dbmod.get_engine().dispose()
    finally:
        config.get_settings.cache_clear()
        dbmod.get_engine.cache_clear()
        dbmod.session_factory.cache_clear()
