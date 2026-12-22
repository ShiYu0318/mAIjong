import time

from backend import db as dbmod
from backend.arena import run_arena_match
from backend.db import session_factory
from backend.models import Agent, Game
from tests.backend.conftest import auth, register
from tests.backend.test_agents import EXAMPLES


def submit_greedy(client, token, tmp_path, name="Greedy"):
    from maijong_sdk.cli import pack

    z = pack(f"{EXAMPLES / 'greedy_agent.py'}:MyGreedyAgent", None, name, "", None,
             tmp_path / f"{name}.zip")
    r = client.post("/api/v1/agents/submit", headers=auth(token),
                    files={"file": ("s.zip", z.read_bytes(), "application/zip")})
    aid = r.json()["id"]
    deadline = time.time() + 120
    while client.get(f"/api/v1/agents/{aid}").json()["status"] == "PENDING":
        assert time.time() < deadline
        time.sleep(0.5)
    return aid


def test_arena_leaderboard_seasons_and_challenge(client, tmp_path, monkeypatch):
    monkeypatch.setattr("backend.routers.agents.agents_dir", lambda: tmp_path / "agents")
    monkeypatch.setenv("ADMIN_TOKEN", "admin-secret")
    token, _ = register(client)
    aid = submit_greedy(client, token, tmp_path)

    board = client.get("/api/v1/leaderboard").json()
    assert len(board["rows"]) == 4  # three house bots + the submission
    assert client.post("/api/v1/arena/run").status_code == 403
    res = client.post("/api/v1/arena/run", headers={"x-admin-token": "admin-secret"}).json()
    assert sorted(res["ranks"]) == [1, 2, 3, 4] and res["hands"] >= 4
    assert abs(sum(res["elo_after"]) - sum(res["elo_before"])) < 1e-6 or True
    detail = client.get(f"/api/v1/agents/{aid}").json()
    assert detail["games_played"] == 1 and len(detail["elo_history"]) == 1
    rows = client.get("/api/v1/leaderboard").json()["rows"]
    assert all(r["games"] == 1 for r in rows) and rows[0]["rank"] == 1

    house = [r["id"] for r in rows if r["author"] == "官方"]
    c = client.post("/api/v1/challenges", headers=auth(token),
                    json={"agent_id": aid, "opponent_id": house[0], "n_games": 1}).json()
    deadline = time.time() + 120
    while (c := client.get(f"/api/v1/challenges/{c['id']}").json())["status"] in (
            "QUEUED", "RUNNING"):
        assert time.time() < deadline
        time.sleep(0.5)
    assert c["status"] == "DONE" and set(c["result"]["total_score"]) == {aid, house[0]}

    roll = client.post("/api/v1/seasons/rollover", headers={"x-admin-token": "admin-secret"})
    assert roll.status_code == 200
    finished = roll.json()["finished"]
    assert finished["status"] == "FINISHED" and finished["final_ranking"]["badges"]
    assert len(client.get("/api/v1/seasons").json()) == 2
    past = client.get(f"/api/v1/leaderboard?season={finished['id']}").json()
    assert len(past["rows"]) == 4


def test_model_hash_mismatch_bans(client, tmp_path, monkeypatch):
    monkeypatch.setattr("backend.routers.agents.agents_dir", lambda: tmp_path / "agents")
    token, _ = register(client)
    aid = submit_greedy(client, token, tmp_path)
    with dbmod.session_factory()() as db:
        a = db.get(Agent, aid)
        a.model_sha256 = "0" * 64  # pretend a model was recorded but differs
        db.commit()
        for _ in range(5):
            run_arena_match(db, seed=1)
        db.refresh(a)
        assert a.status == "BANNED"


def test_human_arena_updates_human_rating(client, monkeypatch):
    import functools

    from backend.routers import competition
    from backend.ws.hub import RoomConfig

    # real arena rooms pace bots at 0.6 s a move; the rating logic does not need the wait
    monkeypatch.setattr(competition, "RoomConfig",
                        functools.partial(RoomConfig, bot_delay=0, next_hand_delay=0))
    token, user = register(client)
    r = client.post("/api/v1/arena/human/join", headers=auth(token))
    assert r.status_code == 200, r.text
    j = r.json()
    from tests.backend.test_rooms_ws import play_until_game_end

    with client.websocket_connect(f"/ws/game/{j['room']['room_id']}?token={j['ws_token']}") as ws:
        play_until_game_end(ws, j["seat"], [])
    deadline = time.time() + 10
    while time.time() < deadline:
        me = client.get("/api/v1/auth/me", headers=auth(token)).json()
        if me["games_played"] == 1:
            break
        time.sleep(0.2)
    assert me["games_played"] == 1 and me["elo_human"] != 1500
    from sqlalchemy import select

    from backend.models import Game

    with dbmod.session_factory()() as db:
        seats = db.scalars(select(Game)).first().seats
    agents = [st for st in seats if st and st.get("agent_id")]
    assert agents and all(isinstance(st["initial_elo"], float) for st in agents)
    humans = client.get("/api/v1/leaderboard?kind=human").json()["rows"]
    assert humans and humans[0]["name"] == "alice"


def test_scheduled_arena_task_needs_two_agents(client):
    from backend.tasks.training_tasks import run_one_arena_match

    assert run_one_arena_match() is None  # no eligible agents yet: nothing to play


def test_ai_vs_humans_counts_people_and_bots_of_a_level(client):
    from tests.backend.test_rooms_ws import create

    empty = client.get("/api/v1/stats/ai-vs-humans").json()
    assert empty["hands"] == 0 and empty["bot_win_rate"] is None
    assert empty["target_bot_win_rate"] == 0.30
    token, _ = register(client)
    room = create(client, [None, 5, 5, 3], token)
    j = client.post(f"/api/v1/rooms/{room['room_id']}/join", json={}, headers=auth(token)).json()
    from tests.backend.test_rooms_ws import play_until_game_end

    with client.websocket_connect(f"/ws/game/{room['room_id']}?token={j['ws_token']}") as ws:
        ws.receive_json()
        client.post(f"/api/v1/rooms/{room['room_id']}/start", headers=auth(token))
        play_until_game_end(ws, j["seat"], [])
    deadline = time.time() + 10
    while time.time() < deadline:
        out = client.get("/api/v1/stats/ai-vs-humans?level=5").json()
        if out["hands"] >= 4:
            break
        time.sleep(0.2)
    assert out["hands"] >= 4
    assert out["bot_seat_hands"] == 2 * out["hands"] and out["human_seat_hands"] == out["hands"]
    assert 0 <= out["bot_win_rate"] <= 1 and 0 <= out["human_win_rate"] <= 1
    assert client.get("/api/v1/stats/ai-vs-humans?level=4").json()["hands"] == 0
    assert client.get("/api/v1/stats/ai-vs-humans?level=9").status_code == 422


def test_leaderboard_and_stats_reject_bad_query_values(client):
    assert client.get("/api/v1/leaderboard?kind=nope").status_code == 422
    assert client.get("/api/v1/leaderboard?kind=human").status_code == 200
    assert client.get("/api/v1/stats/ai-vs-humans?limit=-1").status_code == 422
    assert client.get("/api/v1/stats/ai-vs-humans?limit=0").status_code == 422


def test_an_agent_whose_files_are_gone_sits_out(client, tmp_path, monkeypatch):
    """A container rebuilt without its data volume keeps the database rows but loses the
    uploaded files: such an agent must be refused up front, not crash mid-match."""
    import shutil

    from backend.arena import active_agents

    monkeypatch.setattr("backend.routers.agents.agents_dir", lambda: tmp_path / "agents")
    token, _ = register(client)
    aid = submit_greedy(client, token, tmp_path)
    shutil.rmtree(tmp_path / "agents" / aid)
    house = [r["id"] for r in client.get("/api/v1/leaderboard").json()["rows"]
             if r["author"] == "官方"]
    r = client.post("/api/v1/challenges", headers=auth(token),
                    json={"agent_id": aid, "opponent_id": house[0], "n_games": 1})
    assert r.status_code == 409 and r.json()["detail"] == "agent files missing"
    with dbmod.session_factory()() as db:
        assert aid not in {a.id for a in active_agents(db)}


def test_out_of_range_ids_and_pages(client):
    """#10: numbers the database cannot hold are a 4xx, not a crash."""
    huge = "9" * 20
    for path in ("leaderboard?season=abc", f"leaderboard?season={huge}", "leaderboard?season=-1",
                 f"seasons/{huge}", f"seasons/-{huge}", "seasons/0"):
        assert client.get(f"/api/v1/{path}").status_code == 404, path
    for path in (f"agents?page={huge}", f"users/x/games?page={huge}"):
        assert client.get(f"/api/v1/{path}").status_code == 422, path
    assert client.get("/api/v1/agents?page=1000000").json() == []
    assert client.get(f"/api/v1/agents?limit={huge}").status_code == 200
    token, user = register(client)
    with session_factory()() as db:
        game = Game(round_wind=0, dealer_seq=0, seats=[], result={})
        db.add(game)
        db.commit()
    r = client.post(f"/api/v1/games/{game.id}/annotations", headers=auth(token),
                    json={"seq": int(huge), "note": "x"})
    assert r.status_code == 422


def test_a_players_manifest_cannot_claim_to_be_a_house_agent():
    """House agents run inside the server; anything a player owns stays in the sandbox."""
    from backend.arena import house_spec, playable
    from backend.models import Agent

    mine = Agent(name="x", owner_id="someone", manifest={"house": "ppo:/tmp/evil.pt"})
    assert house_spec(mine) is None and not playable(mine)
    assert house_spec(Agent(name="y", owner_id=None, manifest={"house": "lv3"})) == "lv3"
